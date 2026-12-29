package com.mexxz.bugger

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.PrintWriter
import java.net.Inet4Address
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.Socket
import java.util.concurrent.Executors

/**
 * Live TCP JSON-lines bridge to Windows mexxz_bugger.exe over `adb reverse tcp:3899 tcp:3899`.
 * Works without Shizuku or root — privileged commands execute through the PC ADB host.
 */
object CompanionBridge {
    private const val HOST = "127.0.0.1"
    private const val PORT = 3899

    @Volatile
    var isConnected: Boolean = false
        private set

    @Volatile
    private var running = false

    @Volatile
    private var writer: PrintWriter? = null

    @Volatile
    private var socket: Socket? = null

    private val mainHandler = Handler(Looper.getMainLooper())
    private val sendExec = Executors.newSingleThreadExecutor()
    private var appContext: Context? = null
    private var statusListener: ((Boolean) -> Unit)? = null
    private var outputListener: ((String) -> Unit)? = null

    fun setListeners(onStatus: ((Boolean) -> Unit)?, onOutput: ((String) -> Unit)?) {
        statusListener = onStatus
        outputListener = onOutput
        onStatus?.invoke(isConnected)
    }

    fun start(context: Context) {
        appContext = context.applicationContext
        if (running) return
        running = true
        Thread({ loop() }, "MexxzBridgeClient").start()
    }

    fun isNotifAccessEnabled(context: Context): Boolean {
        val enabled = Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners") ?: return false
        return enabled.contains(context.packageName)
    }

    private fun setConnected(value: Boolean) {
        if (isConnected == value) return
        isConnected = value
        mainHandler.post { statusListener?.invoke(value) }
    }

    private fun loop() {
        while (running) {
            try {
                val s = Socket()
                s.connect(InetSocketAddress(HOST, PORT), 2500)
                s.soTimeout = 0
                socket = s
                writer = PrintWriter(s.getOutputStream(), true)
                setConnected(true)

                sendHello()
                sendApps()

                val reader = BufferedReader(InputStreamReader(s.getInputStream()))
                while (running) {
                    val line = reader.readLine() ?: break
                    handleIncoming(line)
                }
            } catch (_: Throwable) {
                // PC bridge offline — retry automatically
            } finally {
                try { socket?.close() } catch (_: Throwable) {}
                socket = null
                writer = null
                setConnected(false)
            }
            if (running) {
                try { Thread.sleep(2500) } catch (_: InterruptedException) {}
            }
        }
    }

    fun sendJson(obj: JSONObject) {
        sendExec.execute {
            try {
                writer?.println(obj.toString())
            } catch (_: Throwable) {
            }
        }
    }

    fun sendHello() {
        val ctx = appContext ?: return
        val bmIntent = ctx.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val level = bmIntent?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = bmIntent?.getIntExtra(BatteryManager.EXTRA_SCALE, 100) ?: 100
        val status = bmIntent?.getIntExtra(BatteryManager.EXTRA_STATUS, -1) ?: -1
        val pct = if (level >= 0 && scale > 0) (level * 100 / scale) else -1
        val charging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL

        val obj = JSONObject()
            .put("type", "hello")
            .put("brand", Build.MANUFACTURER)
            .put("model", Build.MODEL)
            .put("android", Build.VERSION.RELEASE)
            .put("sdk", Build.VERSION.SDK_INT)
            .put("notif_access", isNotifAccessEnabled(ctx))
            .put("battery", pct)
            .put("charging", charging)
            .put("ip", getLocalIpv4() ?: "")
        sendJson(obj)
    }

    fun sendApps() {
        val ctx = appContext ?: return
        Thread {
            try {
                val pm = ctx.packageManager
                val arr = JSONArray()
                val installed = pm.getInstalledApplications(PackageManager.GET_META_DATA)
                for (ai in installed) {
                    if (pm.getLaunchIntentForPackage(ai.packageName) == null) continue
                    val label = try { pm.getApplicationLabel(ai).toString() } catch (_: Throwable) { ai.packageName }
                    arr.put(JSONObject().put("pkg", ai.packageName).put("label", label))
                }
                sendJson(JSONObject().put("type", "apps").put("items", arr))
            } catch (_: Throwable) {
            }
        }.start()
    }

    fun sendNotification(pkg: String, title: String, text: String) {
        sendJson(
            JSONObject()
                .put("type", "notif")
                .put("pkg", pkg)
                .put("title", title)
                .put("text", text)
        )
    }

    fun sendClipboardFromPhone() {
        val ctx = appContext ?: return
        mainHandler.post {
            try {
                val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                val txt = cm.primaryClip?.getItemAt(0)?.coerceToText(ctx)?.toString().orEmpty()
                if (txt.isNotEmpty()) {
                    sendJson(JSONObject().put("type", "clipboard").put("text", txt))
                    Toast.makeText(ctx, "Clipboard sent to PC", Toast.LENGTH_SHORT).show()
                }
            } catch (_: Throwable) {
            }
        }
    }

    fun requestPcShell(cmd: String) {
        sendJson(JSONObject().put("type", "exec_adb").put("cmd", cmd))
    }

    private fun handleIncoming(raw: String) {
        val ctx = appContext ?: return
        try {
            val msg = JSONObject(raw)
            when (msg.optString("type")) {
                "ping" -> sendHello()
                "get_apps" -> sendApps()
                "toast" -> {
                    val text = msg.optString("text")
                    mainHandler.post { Toast.makeText(ctx, text, Toast.LENGTH_SHORT).show() }
                }
                "clipboard_set" -> {
                    val text = msg.optString("text")
                    mainHandler.post {
                        val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        cm.setPrimaryClip(ClipData.newPlainText("mexxz bugger", text))
                    }
                }
                "open_app" -> {
                    val pkg = msg.optString("pkg")
                    val intent = ctx.packageManager.getLaunchIntentForPackage(pkg)
                    if (intent != null) {
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        ctx.startActivity(intent)
                    }
                }
                "cmd_result" -> {
                    val out = msg.optString("output")
                    mainHandler.post { outputListener?.invoke(out) }
                }
            }
        } catch (_: Throwable) {
        }
    }

    private fun getLocalIpv4(): String? {
        return try {
            val ifaces = NetworkInterface.getNetworkInterfaces() ?: return null
            for (iface in ifaces) {
                if (!iface.isUp || iface.isLoopback) continue
                for (addr in iface.inetAddresses) {
                    if (addr is Inet4Address && !addr.isLoopbackAddress) return addr.hostAddress
                }
            }
            null
        } catch (_: Throwable) {
            null
        }
    }
}
