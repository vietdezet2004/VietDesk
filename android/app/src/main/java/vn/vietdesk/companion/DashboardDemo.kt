package vn.vietdesk.companion

import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.sin

internal object DashboardDemo {
    fun thermal(second: Long): List<Double> = listOf(
        68 + 6 * sin(second / 6.0) + 3 * sin(second / 2.7),
        57 + 5 * sin(second / 8.0) + 2 * sin(second / 3.0),
        42 + 2 * sin(second / 12.0),
    )

    fun snapshot(now: Long): JSONObject {
        val (cpu, gpu, disk) = thermal(now)
        val metrics = JSONObject().put("at", now).put("cpu_percent", 42).put("gpu_percent", 31)
            .put("ram_used", 17L shl 30).put("ram_total", 32L shl 30)
            .put("disk_read", 38_400_000).put("disk_write", 9_200_000)
            .put("net_in", 12_500_000).put("net_out", 1_800_000)
            .put("vram_used_mib", 2460).put("vram_total_mib", 8192)
            .put("cpu_c", cpu).put("gpu_c", gpu).put("disk_c", disk)
        val quotas = JSONArray()
        for ((name, windows) in listOf(
            "Claude Code" to listOf(72 to ("5 giờ" to 5400), 84 to ("7 ngày" to 259200)),
            "Codex" to listOf(48 to ("5 giờ" to 8100), 76 to ("7 ngày" to 345600)),
            "Antigravity" to listOf(86 to ("Gemini · 5 giờ" to 11100), 92 to ("Tuần" to 432000)),
        )) {
            val rows = JSONArray()
            for ((amount, window) in windows) {
                rows.put(JSONObject().put("name", window.first).put("remaining", amount)
                    .put("unit", "%").put("reset_at", now + window.second))
            }
            quotas.put(JSONObject().put("source", name).put("at", now).put("rows", rows))
        }
        return JSONObject().put("metrics", metrics).put("quotas", quotas)
    }
}
