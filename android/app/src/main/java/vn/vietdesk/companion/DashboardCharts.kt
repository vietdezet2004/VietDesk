package vn.vietdesk.companion

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.View
import kotlin.math.ceil
import kotlin.math.floor

internal object DashboardColors {
    val canvas = Color.rgb(240, 244, 250)
    val surface = Color.WHITE
    val ink = Color.rgb(20, 35, 64)
    val muted = Color.rgb(79, 98, 126)
    val border = Color.rgb(220, 228, 241)
    val soft = Color.rgb(236, 241, 252)
    val blue = Color.rgb(63, 85, 200)
    val purple = Color.rgb(122, 76, 191)
    val teal = Color.rgb(0, 120, 118)
    val amber = Color.rgb(156, 80, 29)
    val thermal = listOf(amber, purple, teal)
    val agents = listOf(amber, teal, blue)
}

internal fun Context.dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()

internal fun Context.rounded(color: Int, radius: Int, stroke: Int? = null) = GradientDrawable().apply {
    setColor(color)
    cornerRadius = dp(radius).toFloat()
    if (stroke != null) setStroke(dp(1), stroke)
}

internal data class ThermalSample(val second: Long, val values: List<Double?>)

internal class ThermalHistory {
    private val entries = ArrayDeque<ThermalSample>()

    fun clear() = entries.clear()

    fun record(second: Long, values: List<Double?>) {
        if (second <= 0 || second == entries.lastOrNull()?.second) return
        if ((entries.lastOrNull()?.second ?: 0) > second) entries.clear()
        entries.addLast(ThermalSample(second, values))
        while (entries.first().second < second - 60) entries.removeFirst()
    }

    fun samples(): List<ThermalSample> = entries.toList()
}

internal class QuotaRing(context: Context) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private var percent: Double? = null
    private var stale = false
    private var color = DashboardColors.blue

    fun update(remaining: Double?, accent: Int, isStale: Boolean) {
        percent = remaining?.takeIf { it.isFinite() && it in 0.0..100.0 }
        color = accent
        stale = isStale
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val radius = minOf(width, height) / 2f - context.dp(5)
        if (radius <= 0) return
        val x = width / 2f
        val y = height / 2f
        val arc = RectF(x - radius, y - radius, x + radius, y + radius)
        paint.style = Paint.Style.STROKE
        paint.strokeWidth = context.dp(5).toFloat()
        paint.strokeCap = Paint.Cap.ROUND
        paint.color = DashboardColors.border
        canvas.drawOval(arc, paint)
        percent?.let {
            paint.color = if (stale) DashboardColors.muted else color
            canvas.drawArc(arc, -90f, (it * 3.6).toFloat(), false, paint)
        }
        val caption = percent?.let { "${it.toInt().let { whole -> if (it > 0 && whole == 0) "<1" else whole }}%" } ?: "—"
        paint.style = Paint.Style.FILL
        paint.color = DashboardColors.ink
        paint.typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        paint.textAlign = Paint.Align.CENTER
        paint.textSize = minOf(21f * resources.displayMetrics.scaledDensity, radius * 0.84f)
        canvas.drawText(caption, x, y - (paint.ascent() + paint.descent()) / 2, paint)
    }
}

internal class TemperatureChart(context: Context) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private var history = emptyList<ThermalSample>()
    private var series = emptyList<Int>()

    fun update(samples: List<ThermalSample>, enabled: List<Int>) {
        history = samples
        series = enabled
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val left = context.dp(42).toFloat()
        val right = width - context.dp(12).toFloat()
        val top = context.dp(12).toFloat()
        val bottom = height - context.dp(25).toFloat()
        if (right <= left || bottom <= top) return
        val values = history.flatMap { point -> series.mapNotNull { point.values[it] } }
        val low = values.minOrNull()?.let { floor((it - 3) / 5) * 5 } ?: 30.0
        val high = values.maxOrNull()?.let { ceil((it + 3) / 5) * 5 } ?: 90.0
        val end = history.lastOrNull()?.second ?: 0
        paint.textSize = 11f * resources.displayMetrics.scaledDensity
        for (step in 0..2) {
            val y = top + (bottom - top) * step / 2
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = 1f
            paint.color = DashboardColors.border
            canvas.drawLine(left, y, right, y, paint)
            paint.style = Paint.Style.FILL
            paint.color = DashboardColors.muted
            paint.textAlign = Paint.Align.RIGHT
            canvas.drawText("${(high - (high - low) * step / 2).toInt()}°", left - context.dp(7), y + context.dp(4), paint)
        }
        paint.textAlign = Paint.Align.LEFT
        canvas.drawText("60 giây trước", left, height - context.dp(5).toFloat(), paint)
        paint.textAlign = Paint.Align.RIGHT
        canvas.drawText("Gần nhất", right, height - context.dp(5).toFloat(), paint)
        if (values.isEmpty()) {
            paint.textAlign = Paint.Align.CENTER
            canvas.drawText("Chưa có số đo từ cảm biến", (left + right) / 2, (top + bottom) / 2 - context.dp(8), paint)
            return
        }
        for (index in series) {
            val line = Path()
            var previous: Long? = null
            var lastX = 0f
            var lastY = 0f
            for (sample in history) {
                val value = sample.values[index]
                if (value == null) {
                    previous = null
                    continue
                }
                lastX = (right - (end - sample.second) * (right - left) / 60).coerceIn(left, right)
                lastY = bottom - ((value - low) / (high - low) * (bottom - top)).toFloat()
                if (previous?.let { sample.second - it in 1..4 } == true) line.lineTo(lastX, lastY)
                else line.moveTo(lastX, lastY)
                previous = sample.second
            }
            paint.color = DashboardColors.thermal[index]
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = context.dp(2).toFloat()
            paint.strokeJoin = Paint.Join.ROUND
            paint.strokeCap = Paint.Cap.ROUND
            canvas.drawPath(line, paint)
            if (previous != null) {
                paint.style = Paint.Style.FILL
                canvas.drawCircle(lastX, lastY, context.dp(3).toFloat(), paint)
            }
        }
    }
}
