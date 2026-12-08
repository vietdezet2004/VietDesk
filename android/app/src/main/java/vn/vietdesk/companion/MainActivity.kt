package vn.vietdesk.companion

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.ProgressiveMediaSource
import androidx.media3.ui.PlayerView
import com.google.zxing.BinaryBitmap
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.Executors

@UnstableApi
class MainActivity : Activity() {
    private val ui = Handler(Looper.getMainLooper())
    private val io = Executors.newSingleThreadExecutor()
    private val prefs by lazy { getSharedPreferences("dashboard", MODE_PRIVATE) }
    private val metrics = listOf("CPU", "RAM", "Đọc/ghi ổ đĩa", "Mạng tải xuống/tải lên",
        "GPU", "VRAM", "Nhiệt độ CPU", "Nhiệt độ GPU", "Nhiệt độ ổ đĩa")
    private lateinit var status: TextView
    private lateinit var cards: LinearLayout
    private lateinit var quota: TextView
    private lateinit var disconnect: Button
    private lateinit var displayButton: Button
    private lateinit var video: PlayerView
    private lateinit var dashboard: LinearLayout
    private lateinit var videoStats: TextView
    private var player: ExoPlayer? = null
    private var displaySelected = false
    private val videoRetry = Runnable { openVideo() }
    private var visible = false
    private var newest: JSONObject? = null
    private var session: Link? = null
    private var generation = 0
    private var trouble = 0
    private var waiting = false
    private val warned = mutableSetOf<String>()
    private val tick = Runnable { fetch() }

    private data class Link(val port: Int, val token: String)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val wrapper = ScrollView(this).apply {
            setBackgroundColor(Color.rgb(16, 25, 30))
            setOnApplyWindowInsetsListener { view, insets ->
                val bar = insets.getInsets(android.view.WindowInsets.Type.systemBars())
                view.setPadding(bar.left, bar.top, bar.right, bar.bottom)
                insets
            }
        }
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(20), dp(20), dp(20))
        }
        wrapper.addView(body)
        setContentView(wrapper)
        body.addView(label("VietDesk", 32))
        status = label("Mở Bảng hiệu năng trên laptop để ghép nối.", 16)
        body.addView(status)
        val buttons = LinearLayout(this)
        body.addView(buttons)
        buttons.addView(button("Quét QR") { scan() })
        buttons.addView(button("Bố cục") { configureCards() })
        disconnect = button("Ngắt") {
            val link = session
            reset("Đã ngắt bảng theo dõi.")
            if (link != null) io.execute { runCatching { call(link, "POST", "/disconnect") } }
        }.also { buttons.addView(it) }
        disconnect.isEnabled = false
        displayButton = button("Màn hình mở rộng") {
            displaySelected = !displaySelected
            if (displaySelected) openVideo() else stopVideo()
            renderMode()
        }
        displayButton.isEnabled = false
        body.addView(displayButton)
        video = PlayerView(this).apply { useController = false }
        body.addView(video, LinearLayout.LayoutParams(-1, dp(240)))
        videoStats = label("", 14)
        body.addView(videoStats)
        dashboard = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        body.addView(dashboard)
        dashboard.addView(Switch(this).apply {
            text = "Giữ màn hình sáng"
            isChecked = prefs.getBoolean("keep_screen", false)
            setOnCheckedChangeListener { _, checked ->
                prefs.edit().putBoolean("keep_screen", checked).apply()
                applyScreenPreference()
            }
        })
        dashboard.addView(Switch(this).apply {
            text = "Hiện số liệu dưới Display 3"
            isChecked = prefs.getBoolean("video_stats", false)
            setOnCheckedChangeListener { _, checked -> prefs.edit().putBoolean("video_stats", checked).apply() }
        })
        cards = LinearLayout(this)
        dashboard.addView(cards)
        dashboard.addView(label("Quota agent", 22))
        dashboard.addView(button("Cảnh báo quota") { configureAlerts() })
        quota = label("Chưa có dữ liệu", 17)
        dashboard.addView(quota)
        showSnapshot()
        renderMode()
        applyScreenPreference()
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    private fun label(value: String, size: Int) = TextView(this).apply {
        text = value
        textSize = size.toFloat()
        setTextColor(Color.rgb(228, 241, 238))
        setPadding(dp(8), dp(9), dp(8), dp(9))
    }

    private fun button(title: String, action: () -> Unit) = Button(this).apply {
        text = title
        isAllCaps = false
        setOnClickListener { action() }
    }

    private fun applyScreenPreference() {
        if (prefs.getBoolean("keep_screen", false)) {
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        } else {
            window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
    }

    override fun onStart() {
        super.onStart()
        visible = true
        schedule(0)
        if (displaySelected) openVideo()
    }

    override fun onStop() {
        visible = false
        ui.removeCallbacks(tick)
        stopVideo()
        super.onStop()
    }

    override fun onDestroy() {
        generation++
        io.shutdownNow()
        super.onDestroy()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        showSnapshot()
        renderMode()
    }

    private fun scan() {
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(Intent(MediaStore.ACTION_IMAGE_CAPTURE), 1)
        } catch (_: ActivityNotFoundException) {
            status.text = "Điện thoại chưa có ứng dụng camera để quét QR."
        }
    }

    @Deprecated("Camera intent delivers a thumbnail through the platform activity result")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != 1 || resultCode != RESULT_OK) return
        @Suppress("DEPRECATION")
        val photo = data?.extras?.get("data") as? Bitmap
        val value = runCatching {
            requireNotNull(photo)
            val pixels = IntArray(photo.width * photo.height)
            photo.getPixels(pixels, 0, photo.width, 0, 0, photo.width, photo.height)
            QRCodeReader().decode(BinaryBitmap(HybridBinarizer(
                RGBLuminanceSource(photo.width, photo.height, pixels)
            ))).text
        }.getOrNull()
        val match = value?.let { Regex("vietdesk://dashboard/(\\d{1,5})/([A-Za-z0-9_-]{32})").matchEntire(it) }
        val port = match?.groupValues?.get(1)?.toIntOrNull()
        if (match == null || port == null || port !in 1..65535) {
            status.text = "Chưa đọc được mã VietDesk. Hãy đưa mã vào giữa khung và thử lại."
            return
        }
        reset("Đang ghép nối với laptop…")
        val request = generation
        io.execute {
            val link = runCatching {
                val answer = call(Link(port, match.groupValues[2]), "POST", "/pair")
                Link(port, requireNotNull(answer).getString("token"))
            }.getOrNull()
            ui.post {
                if (request != generation) return@post
                session = link
                disconnect.isEnabled = link != null
                status.text = if (link == null) "Ghép nối thất bại. Mở mã mới trên laptop." else "Đang nhận số liệu…"
                schedule(0)
            }
        }
    }

    private fun reset(message: String) {
        generation++
        session = null
        displaySelected = false
        stopVideo()
        newest = null
        trouble = 0
        waiting = false
        ui.removeCallbacks(tick)
        disconnect.isEnabled = false
        status.text = message
        showSnapshot()
        renderMode()
    }

    private fun schedule(delay: Long) {
        ui.removeCallbacks(tick)
        if (visible && session != null) ui.postDelayed(tick, delay)
    }

    private fun fetch() {
        val current = session ?: return
        if (!visible || waiting) return
        val request = generation
        waiting = true
        io.execute {
            val result = runCatching { call(current, "GET", "/snapshot") }
            ui.post {
                if (request != generation) return@post
                waiting = false
                if (result.isSuccess) {
                    val snapshot = result.getOrNull()
                    if (snapshot == null) {
                        reset("Phiên đã hết hạn. Quét mã mới để tiếp tục.")
                        return@post
                    }
                    newest = snapshot
                    trouble = 0
                    val at = snapshot.optJSONObject("metrics")?.optLong("at", 0) ?: 0
                    status.text = if (at > 0) "Đã cập nhật ${clock(at)}" else "Đang nhận số liệu…"
                    if (displaySelected && !snapshot.optBoolean("display")) {
                        displaySelected = false
                        stopVideo()
                    }
                    showSnapshot()
                    renderMode()
                } else {
                    trouble = (trouble + 1).coerceAtMost(5)
                    val at = newest?.optJSONObject("metrics")?.optLong("at", 0) ?: 0
                    status.text = if (at > 0) "Đang nối lại · Số liệu từ ${clock(at)}" else "Đang nối lại…"
                    showQuotas()
                }
                schedule(if (trouble == 0) 1000 else trouble * 2000L)
            }
        }
    }

    private fun call(link: Link, method: String, endpoint: String): JSONObject? {
        val connection = URI("http://127.0.0.1:${link.port}$endpoint").toURL().openConnection() as HttpURLConnection
        try {
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 2500
            connection.readTimeout = 2500
            connection.requestMethod = method
            connection.setRequestProperty("Authorization", "Bearer ${link.token}")
            val code = connection.responseCode
            if (code == 401) return null
            check(code == 200)
            return JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
        } finally {
            connection.disconnect()
        }
    }

    private fun configureCards() {
        val order = cardOrder().toMutableList()
        val list = order.toTypedArray()
        val checked = BooleanArray(list.size) { prefs.getBoolean(list[it], true) }
        AlertDialog.Builder(this).setTitle("Ô hiệu năng")
            .setMultiChoiceItems(list, checked) { _, which, enabled -> checked[which] = enabled }
            .setNeutralButton("Đổi thứ tự") { _, _ -> chooseFirst(order) }
            .setPositiveButton("Lưu") { _, _ ->
                prefs.edit().apply { list.forEachIndexed { index, name -> putBoolean(name, checked[index]) } }.apply()
                showSnapshot()
            }.setNegativeButton("Hủy", null).show()
    }

    private fun renderMode() {
        displayButton.text = if (displaySelected) "Về bảng theo dõi" else "Màn hình mở rộng"
        displayButton.isEnabled = displaySelected || newest?.optBoolean("display") == true
        dashboard.visibility = if (displaySelected) View.GONE else View.VISIBLE
        video.visibility = if (displaySelected) View.VISIBLE else View.GONE
        videoStats.visibility = if (displaySelected && prefs.getBoolean("video_stats", false)) View.VISIBLE else View.GONE
        video.layoutParams.height = (resources.displayMetrics.widthPixels * 9 / 16).coerceAtLeast(dp(180))
        video.requestLayout()
    }

    private fun openVideo() {
        val link = session ?: return
        if (!visible || !displaySelected || player != null) return
        val http = DefaultHttpDataSource.Factory()
            .setConnectTimeoutMs(2500).setReadTimeoutMs(3000)
            .setDefaultRequestProperties(mapOf("Authorization" to "Bearer ${link.token}"))
        val source = ProgressiveMediaSource.Factory(http).createMediaSource(
            MediaItem.fromUri("http://127.0.0.1:${link.port}/display.ts")
        )
        val load = DefaultLoadControl.Builder().setBufferDurationsMs(400, 1800, 150, 250).build()
        val stream = ExoPlayer.Builder(this).setLoadControl(load).build()
        player = stream
        video.player = stream
        stream.addListener(object : Player.Listener {
            override fun onPlayerError(error: PlaybackException) = retryVideo()
            override fun onPlaybackStateChanged(state: Int) {
                if (state == Player.STATE_ENDED) retryVideo()
            }
        })
        stream.setMediaSource(source)
        stream.prepare()
        stream.playWhenReady = true
    }

    private fun retryVideo() {
        stopVideo()
        if (visible && displaySelected) ui.postDelayed(videoRetry, 1000)
    }

    private fun stopVideo() {
        ui.removeCallbacks(videoRetry)
        val stream = player
        player = null
        video.player = null
        stream?.release()
    }

    private fun chooseFirst(order: MutableList<String>) {
        AlertDialog.Builder(this).setTitle("Đưa ô lên đầu")
            .setItems(order.toTypedArray()) { _, index ->
                order.add(0, order.removeAt(index))
                prefs.edit().putString("order", order.joinToString("|")).apply()
                showSnapshot()
            }.show()
    }

    private fun clock(seconds: Long) = DateFormat.getTimeInstance(DateFormat.SHORT).format(Date(seconds * 1000))

    private fun rate(value: Double) = if (value.isNaN()) "—" else "%.1f MB/s".format(value / 1_000_000)

    private fun degrees(value: Double) = if (value.isNaN()) "Chưa có dữ liệu" else "%.1f °C".format(value)

    private fun cardOrder() = (prefs.getString("order", "").orEmpty().split('|') + metrics)
        .distinct().filter { it in metrics }

    private fun showSnapshot() {
        val data = newest?.optJSONObject("metrics") ?: JSONObject()
        val cp = data.optDouble("cpu_percent")
        val total = data.optDouble("ram_total")
        val gpu = data.optDouble("gpu_percent")
        val vram = data.optDouble("vram_total_mib")
        val values = listOf(
            if (cp.isNaN()) "—" else "%.1f%%".format(cp),
            if (total.isNaN()) "—" else "%.1f / %.1f GiB".format(data.optDouble("ram_used") / (1 shl 30), total / (1 shl 30)),
            "${rate(data.optDouble("disk_read"))} / ${rate(data.optDouble("disk_write"))}",
            "${rate(data.optDouble("net_in"))} / ${rate(data.optDouble("net_out"))}",
            if (gpu.isNaN()) "Chưa có dữ liệu" else "%.0f%%".format(gpu),
            if (vram.isNaN()) "Chưa có dữ liệu" else "%.0f / %.0f MiB".format(data.optDouble("vram_used_mib"), vram),
            degrees(data.optDouble("cpu_c")), degrees(data.optDouble("gpu_c")), degrees(data.optDouble("disk_c")),
        )
        val landscape = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
        cards.orientation = LinearLayout.VERTICAL
        cards.removeAllViews()
        for (group in cardOrder().filter { prefs.getBoolean(it, true) }.chunked(if (landscape) 3 else 2)) {
            val row = LinearLayout(this)
            cards.addView(row)
            for (name in group) {
                val card = label("$name\n${values[metrics.indexOf(name)]}", 16)
                card.setBackgroundColor(Color.rgb(29, 46, 50))
                val params = LinearLayout.LayoutParams(0, -1, 1f)
                params.setMargins(dp(4), dp(4), dp(4), dp(4))
                row.addView(card, params)
            }
        }
        videoStats.text = "CPU ${values[0]}    RAM ${values[1]}    GPU ${values[7]}"
        showQuotas()
    }

    private fun showQuotas() {
        val sources = newest?.optJSONArray("quotas")
        val lines = mutableListOf<String>()
        val now = System.currentTimeMillis() / 1000
        val cutoff = prefs.getInt("alert_at", -1)
        if (sources != null) for (index in 0 until sources.length()) {
            val source = sources.optJSONObject(index) ?: continue
            val provider = source.optString("source")
            val at = source.optLong("at")
            val stale = source.optBoolean("stale") || trouble > 0
            val rows = source.optJSONArray("rows")
            val suffix = if (at > 0) " · ${if (stale) "Dữ liệu cũ, " else ""}${clock(at)}" else ""
            lines.add("$provider$suffix")
            if (rows == null || rows.length() == 0) lines.add("  Chưa có dữ liệu")
            if (rows != null) for (rowIndex in 0 until rows.length()) {
                val row = rows.optJSONObject(rowIndex) ?: continue
                val reset = row.optLong("reset_at")
                val name = row.optString("name")
                val remaining = row.optDouble("remaining")
                val unit = row.optString("unit")
                val amount = if (remaining.isNaN()) "—" else "${"%.1f".format(remaining)}$unit"
                val refresh = if (reset > 0) " · Làm mới ${DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(reset * 1000))}" else ""
                lines.add(if (reset in 1..now) "  $name · Chờ cập nhật" else "  $name · Còn $amount$refresh")
                if (!stale && cutoff >= 0 && unit == "%" && remaining <= cutoff && reset > now &&
                    warned.add("$provider/$name/$reset")) {
                    Toast.makeText(this, "$provider · $name còn $amount", Toast.LENGTH_LONG).show()
                }
            }
        }
        quota.text = lines.ifEmpty { listOf("Chưa có dữ liệu") }.joinToString("\n")
        if (displaySelected && lines.isNotEmpty()) {
            videoStats.text = videoStats.text.toString().substringBefore('\n') + "\n" + lines.take(6).joinToString("\n")
        }
    }

    private fun configureAlerts() {
        val options = intArrayOf(-1, 5, 10, 20)
        AlertDialog.Builder(this).setTitle("Cảnh báo quota khi app đang mở")
            .setSingleChoiceItems(arrayOf("Tắt", "Còn 5%", "Còn 10%", "Còn 20%"),
                options.indexOf(prefs.getInt("alert_at", -1))) { dialog, which ->
                prefs.edit().putInt("alert_at", options[which]).apply()
                dialog.dismiss()
                showQuotas()
            }.setNegativeButton("Đóng", null).show()
    }
}
