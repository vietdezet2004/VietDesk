package vn.vietdesk.companion

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.View
import android.view.Gravity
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
import com.google.zxing.integration.android.IntentIntegrator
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
    private val agents = listOf("Claude Code", "Codex", "Antigravity")
    private val thermalNames = listOf("CPU", "GPU", "Ổ đĩa")
    private val temperatures = ThermalHistory()
    private val thermalKeys = listOf("cpu_c", "gpu_c", "disk_c")
    private lateinit var status: TextView
    private lateinit var modeLabel: TextView
    private lateinit var cards: LinearLayout
    private lateinit var temperaturesPanel: LinearLayout
    private lateinit var chart: TemperatureChart
    private lateinit var thermalLegend: LinearLayout
    private lateinit var quotaTiles: List<QuotaTile>
    private lateinit var previewButton: Button
    private var demo = false
    private var metricLayout = Pair(emptyList<String>(), 0)
    private val metricLabels = mutableMapOf<String, TextView>()
    private val legendValues = mutableMapOf<Int, TextView>()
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
    private data class QuotaTile(val column: LinearLayout, val ring: QuotaRing, val note: TextView)
    private data class QuotaRow(val name: String, val amount: Double, val unit: String, val reset: Long)
    private data class AgentQuota(val at: Long, val stale: Boolean, val rows: List<QuotaRow>)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val wrapper = ScrollView(this).apply {
            setBackgroundColor(DashboardColors.canvas)
            isFillViewport = true
            setOnApplyWindowInsetsListener { view, insets ->
                val bar = insets.getInsets(android.view.WindowInsets.Type.systemBars())
                view.setPadding(bar.left, bar.top, bar.right, bar.bottom)
                insets
            }
        }
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(14), dp(16), dp(26))
        }
        wrapper.addView(body)
        setContentView(wrapper)
        val hero = column().apply {
            background = GradientDrawable(GradientDrawable.Orientation.TL_BR,
                intArrayOf(Color.rgb(24, 39, 81), Color.rgb(61, 63, 142))).apply { cornerRadius = dp(24).toFloat() }
            setPadding(dp(18), dp(16), dp(18), dp(14))
        }
        body.addView(hero)
        hero.addView(label("VIETDESK", 12, Color.rgb(195, 211, 255), true).apply { letterSpacing = 0.22f })
        hero.addView(label("Bảng theo dõi", 29, Color.WHITE, true), margins(top = 4))
        modeLabel = label("CHƯA KẾT NỐI", 11, Color.rgb(194, 216, 255), true).apply { letterSpacing = 0.10f }
        hero.addView(modeLabel, margins(top = 11))
        status = label("Mở Bảng hiệu năng trên laptop để ghép nối.", 14, Color.rgb(228, 236, 255))
        status.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        hero.addView(status, margins(top = 3))
        body.addView(row().apply {
            addView(button("Quét QR", primary = true) { scan() }, equal())
            previewButton = button("Xem giao diện mẫu") { toggleDemo() }
            addView(previewButton, equal(start = 8))
        }, margins(top = 12))
        val buttons = row()
        body.addView(buttons, margins(top = 6))
        disconnect = button("Ngắt") {
            val link = session
            reset("Đã ngắt bảng theo dõi.")
            if (link != null) io.execute { runCatching { call(link, "POST", "/disconnect") } }
        }.also { buttons.addView(it, LinearLayout.LayoutParams(-2, dp(44))) }
        disconnect.isEnabled = false
        displayButton = button("Màn hình mở rộng") {
            displaySelected = !displaySelected
            if (displaySelected) openVideo() else stopVideo()
            renderMode()
        }
        displayButton.isEnabled = false
        buttons.addView(displayButton, equal(start = 8))
        video = PlayerView(this).apply { useController = false }
        body.addView(video, LinearLayout.LayoutParams(-1, dp(240)))
        videoStats = label("", 14, DashboardColors.muted)
        body.addView(videoStats)
        dashboard = column()
        body.addView(dashboard)
        createQuotaPanel()
        createTemperaturePanel()
        dashboard.addView(label("Hiệu năng laptop", 20, bold = true), margins(top = 19, bottom = 8))
        cards = column()
        dashboard.addView(cards)
        val options = panel()
        dashboard.addView(options, margins(top = 12))
        options.addView(row().apply {
            addView(label("Cài đặt hiển thị", 17, bold = true), LinearLayout.LayoutParams(0, -2, 1f))
            addView(button("Bố cục") { configureCards() })
        })
        options.addView(Switch(this).apply {
            text = "Giữ màn hình sáng"
            setTextColor(DashboardColors.ink)
            minHeight = dp(48)
            isChecked = prefs.getBoolean("keep_screen", false)
            setOnCheckedChangeListener { _, checked ->
                prefs.edit().putBoolean("keep_screen", checked).apply()
                applyScreenPreference()
            }
        })
        options.addView(Switch(this).apply {
            text = "Hiện số liệu dưới Display 3"
            setTextColor(DashboardColors.ink)
            minHeight = dp(48)
            isChecked = prefs.getBoolean("video_stats", false)
            setOnCheckedChangeListener { _, checked -> prefs.edit().putBoolean("video_stats", checked).apply() }
        })
        showSnapshot()
        renderMode()
        applyScreenPreference()
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

    private fun row() = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }

    private fun margins(top: Int = 0, bottom: Int = 0) = LinearLayout.LayoutParams(-1, -2).apply {
        topMargin = dp(top)
        bottomMargin = dp(bottom)
    }

    private fun equal(start: Int = 0) = LinearLayout.LayoutParams(0, -1, 1f).apply { marginStart = dp(start) }

    private fun panel() = column().apply {
        background = rounded(DashboardColors.surface, 21, DashboardColors.border)
        setPadding(dp(13), dp(12), dp(13), dp(12))
    }

    private fun label(value: String, size: Int, color: Int = DashboardColors.ink, bold: Boolean = false) = TextView(this).apply {
        text = value
        textSize = size.toFloat()
        setTextColor(color)
        if (bold) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
    }

    private fun button(title: String, primary: Boolean = false, action: () -> Unit) = Button(this).apply {
        text = title
        isAllCaps = false
        textSize = 14f
        minHeight = dp(44)
        minimumHeight = dp(44)
        minWidth = 0
        minimumWidth = 0
        setPadding(dp(12), dp(6), dp(12), dp(6))
        stateListAnimator = null
        val fill = if (primary) DashboardColors.blue else DashboardColors.surface
        background = RippleDrawable(ColorStateList.valueOf(Color.rgb(197, 213, 249)),
            rounded(fill, 14, if (primary) null else DashboardColors.border), null)
        setTextColor(ColorStateList(arrayOf(intArrayOf(-android.R.attr.state_enabled), intArrayOf()),
            intArrayOf(DashboardColors.muted, if (primary) Color.WHITE else DashboardColors.ink)))
        setOnClickListener { action() }
    }

    private fun createQuotaPanel() {
        val panel = panel()
        dashboard.addView(panel, margins(top = 10))
        panel.addView(row().apply {
            addView(label("Quota agent", 19, bold = true), LinearLayout.LayoutParams(0, -2, 1f))
            addView(button("Cảnh báo") { configureAlerts() })
        })
        val tiles = LinearLayout(this)
        panel.addView(tiles, margins(top = 9))
        quotaTiles = agents.mapIndexed { index, provider ->
            val tile = column().apply {
                gravity = Gravity.CENTER_HORIZONTAL
                background = RippleDrawable(ColorStateList.valueOf(DashboardColors.border),
                    rounded(DashboardColors.soft, 15), null)
                setPadding(dp(4), dp(9), dp(4), dp(9))
                isFocusable = true
                setOnClickListener { showQuotaDetail(provider) }
            }
            val name = label(provider, 12, bold = true).apply { gravity = Gravity.CENTER; minLines = 2 }
            val ring = QuotaRing(this)
            val note = label("Chưa có dữ liệu", 11, DashboardColors.muted).apply { gravity = Gravity.CENTER; minLines = 2 }
            tile.addView(name, margins())
            tile.addView(ring, LinearLayout.LayoutParams(-1, dp(63)))
            tile.addView(note, margins(top = 5))
            tiles.addView(tile, equal(if (index == 0) 0 else 7))
            QuotaTile(tile, ring, note)
        }
    }

    private fun createTemperaturePanel() {
        temperaturesPanel = panel()
        dashboard.addView(temperaturesPanel, margins(top = 12))
        temperaturesPanel.addView(label("Nhiệt độ", 20, bold = true))
        temperaturesPanel.addView(label("CPU, GPU và ổ đĩa trong 60 giây gần nhất", 13, DashboardColors.muted), margins(top = 4))
        thermalLegend = LinearLayout(this)
        temperaturesPanel.addView(thermalLegend, margins(top = 12))
        chart = TemperatureChart(this)
        temperaturesPanel.addView(chart, LinearLayout.LayoutParams(-1, dp(142)).apply { topMargin = dp(8) })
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
            IntentIntegrator(this).setDesiredBarcodeFormats(IntentIntegrator.QR_CODE)
                .setPrompt("Đưa mã QR VietDesk vào khung")
                .setBeepEnabled(false).setOrientationLocked(false).initiateScan()
        } catch (_: ActivityNotFoundException) {
            status.text = "Điện thoại chưa có ứng dụng camera để quét QR."
        }
    }

    private fun toggleDemo() {
        if (session != null) return
        if (demo) {
            reset("Mở Bảng hiệu năng trên laptop để ghép nối.")
            return
        }
        demo = true
        val now = System.currentTimeMillis() / 1000
        for (time in now - 60..now) temperatures.record(time, DashboardDemo.thermal(time))
        newest = DashboardDemo.snapshot(now)
        status.text = "Dữ liệu minh họa để xem trước giao diện."
        showSnapshot()
        renderMode()
    }

    @Deprecated("Receives results from the embedded QR scanner")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        @Suppress("DEPRECATION")
        val value = IntentIntegrator.parseActivityResult(requestCode, resultCode, data)?.contents ?: return
        val match = Regex("vietdesk://dashboard/(\\d{1,5})/([A-Za-z0-9_-]{32})").matchEntire(value)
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
                renderMode()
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
        demo = false
        temperatures.clear()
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
                    status.text = if (at > 0) "Đang nhận số liệu từ laptop" else "Đang chờ số liệu…"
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
                    renderMode()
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
        modeLabel.text = when {
            demo -> "XEM TRƯỚC"
            trouble > 0 -> "ĐANG NỐI LẠI"
            session != null -> "ĐÃ KẾT NỐI"
            else -> "CHƯA KẾT NỐI"
        }
        previewButton.text = if (demo) "Thoát xem mẫu" else "Xem giao diện mẫu"
        previewButton.isEnabled = session == null
        disconnect.visibility = if (session != null) View.VISIBLE else View.GONE
        displayButton.text = if (displaySelected) "Về bảng theo dõi" else "Màn hình mở rộng"
        displayButton.isEnabled = displaySelected || newest?.optBoolean("display") == true
        displayButton.visibility = if (displayButton.isEnabled) View.VISIBLE else View.GONE
        dashboard.visibility = if (displaySelected) View.GONE else View.VISIBLE
        video.visibility = if (displaySelected) View.VISIBLE else View.GONE
        videoStats.visibility = if (displaySelected && prefs.getBoolean("video_stats", false)) View.VISIBLE else View.GONE
        val height = ((resources.displayMetrics.widthPixels - dp(32)) * 9 / 16).coerceAtLeast(dp(180))
        if (video.layoutParams.height != height) {
            video.layoutParams.height = height
            video.requestLayout()
        }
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

    private fun degrees(value: Double?) = value?.let { "%.1f °C".format(it) } ?: "— °C"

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
        )
        val current = thermalKeys.map { data.optDouble(it).takeIf { value -> value.isFinite() && value in 0.0..150.0 } }
        temperatures.record(data.optLong("at"), current)
        val visibleSensors = cardOrder().filter { it in metrics.drop(6) && prefs.getBoolean(it, true) }
            .map { metrics.indexOf(it) - 6 }
        temperaturesPanel.visibility = if (visibleSensors.isEmpty()) View.GONE else View.VISIBLE
        if (visibleSensors != legendValues.keys.toList()) {
            thermalLegend.removeAllViews()
            legendValues.clear()
            for (index in visibleSensors) {
                val accent = DashboardColors.thermal[index]
                val legend = column().apply {
                    background = rounded(DashboardColors.soft, 12)
                    setPadding(dp(8), dp(7), dp(8), dp(7))
                }
                legend.addView(label(thermalNames[index], 12, accent, true))
                val value = label("", 16, accent, true)
                legend.addView(value, margins(top = 2))
                thermalLegend.addView(legend, equal(if (legendValues.isEmpty()) 0 else 7))
                legendValues[index] = value
            }
        }
        legendValues.forEach { (index, text) -> text.text = degrees(current[index]) }
        chart.contentDescription = visibleSensors.joinToString(", ", prefix = "Nhiệt độ trong 60 giây. ") {
            "${thermalNames[it]} ${current[it]?.let(::degrees) ?: "chưa có dữ liệu"}"
        }
        chart.update(temperatures.samples(), visibleSensors)

        val landscape = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
        val visibleMetrics = cardOrder().filter { it in metrics.take(6) && prefs.getBoolean(it, true) }
        val count = if (landscape) 3 else 2
        if (metricLayout != (visibleMetrics to count)) {
            metricLayout = visibleMetrics to count
            cards.removeAllViews()
            metricLabels.clear()
            for (group in visibleMetrics.chunked(count)) {
                val line = LinearLayout(this)
                cards.addView(line, margins(bottom = 7))
                for ((index, name) in group.withIndex()) {
                    val tile = panel()
                    tile.addView(label(name, 12, DashboardColors.muted))
                    val value = label("", 16, bold = true)
                    tile.addView(value, margins(top = 6))
                    metricLabels[name] = value
                    line.addView(tile, equal(if (index == 0) 0 else 7))
                }
                repeat(count - group.size) { line.addView(View(this), equal(start = 7)) }
            }
        }
        metricLabels.forEach { (name, text) -> text.text = values[metrics.indexOf(name)] }
        videoStats.text = "CPU ${values[0]}    RAM ${values[1]}    GPU ${degrees(current[1])}"
        showQuotas()
    }

    private fun agentQuota(provider: String): AgentQuota? {
        val sources = newest?.optJSONArray("quotas") ?: return null
        val source = (0 until sources.length()).mapNotNull { sources.optJSONObject(it) }
            .firstOrNull { it.optString("source") == provider } ?: return null
        val rows = source.optJSONArray("rows")
        val windows = if (rows == null) emptyList() else (0 until rows.length()).mapNotNull { index ->
            val row = rows.optJSONObject(index) ?: return@mapNotNull null
            val amount = row.optDouble("remaining").takeIf { it.isFinite() && it >= 0 } ?: return@mapNotNull null
            QuotaRow(row.optString("name"), amount, row.optString("unit"), row.optLong("reset_at"))
        }
        return AgentQuota(source.optLong("at"), source.optBoolean("stale") || trouble > 0, windows)
    }

    private fun showQuotas() {
        val now = System.currentTimeMillis() / 1000
        val cutoff = prefs.getInt("alert_at", -1)
        val videoLines = mutableListOf<String>()
        for ((index, provider) in agents.withIndex()) {
            val tile = quotaTiles[index]
            val quota = agentQuota(provider)
            val rows = quota?.rows.orEmpty()
            val remaining = rows.filter { it.unit == "%" && it.amount <= 100 && (it.reset == 0L || it.reset > now) }
                .minByOrNull { it.amount }
            val note = when {
                rows.isEmpty() -> "Chưa có dữ liệu"
                quota?.stale == true -> "Dữ liệu cũ"
                remaining != null -> remaining.name
                rows.all { it.reset in 1..now } -> "Chờ cập nhật"
                else -> "Xem chi tiết"
            }
            tile.ring.update(remaining?.amount, DashboardColors.agents[index], quota?.stale == true)
            tile.note.text = note
            val summary = remaining?.let { "Còn ${formatQuota(it)}" }
            tile.column.contentDescription = listOfNotNull(provider, summary, note).joinToString(". ")
            if (summary != null) videoLines.add("$provider · $summary")
            if (!demo && quota?.stale == false && cutoff >= 0) {
                for (row in rows) {
                    if (row.unit == "%" && row.amount <= cutoff && row.reset > now && warned.add("$provider/${row.name}/${row.reset}")) {
                        Toast.makeText(this, "$provider · ${row.name} còn ${formatQuota(row)}", Toast.LENGTH_LONG).show()
                    }
                }
            }
        }
        videoStats.text = (listOf(videoStats.text.toString().substringBefore('\n')) + videoLines).joinToString("\n")
    }

    private fun formatQuota(row: QuotaRow) = "${"%.1f".format(row.amount)}${row.unit}"

    private fun showQuotaDetail(provider: String) {
        val quota = agentQuota(provider)
        val now = System.currentTimeMillis() / 1000
        val date = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
        val rows = quota?.rows.orEmpty().map { row ->
            val amount = if (row.reset in 1..now) "Chờ cập nhật" else "Còn ${formatQuota(row)}"
            val reset = if (row.reset > 0) "\nLàm mới ${date.format(Date(row.reset * 1000))}" else ""
            "${row.name} · $amount$reset"
        }
        val message = if (rows.isEmpty()) "Chưa có dữ liệu. Bật chia sẻ $provider trong Bảng hiệu năng trên laptop."
        else {
            val timestamp = if (quota != null && quota.at > 0) {
                "${if (quota.stale) "Dữ liệu cũ" else "Cập nhật"} lúc ${clock(quota.at)}\n\n"
            } else ""
            timestamp + rows.joinToString("\n\n")
        }
        AlertDialog.Builder(this).setTitle(provider).setMessage(message).setPositiveButton("Đóng", null).show()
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
