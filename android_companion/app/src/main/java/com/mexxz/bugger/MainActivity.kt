package com.mexxz.bugger

import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.inputmethod.EditorInfo
import android.widget.Toast
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.mexxz.bugger.databinding.ActivityMainBinding
import java.net.Inet4Address
import java.net.NetworkInterface
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        ViewCompat.setOnApplyWindowInsetsListener(binding.rootContainer) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(bars.left + 32, bars.top + 24, bars.right + 32, bars.bottom + 24)
            insets
        }

        binding.tvAndroidInfo.text = "Dex Companion • Android ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT})"

        wireButtons()
        refreshStatus()

        CompanionBridge.setListeners(
            onStatus = { linked -> updateBridgeUi(linked) },
            onOutput = { text -> appendOutput(text) }
        )
        CompanionBridge.start(applicationContext)
    }

    override fun onDestroy() {
        CompanionBridge.setListeners(null, null)
        super.onDestroy()
    }

    override fun onResume() {
        super.onResume()
        refreshStatus()
        CompanionBridge.sendHello()
    }

    private fun wireButtons() {
        binding.btnSyncPc.setOnClickListener {
            CompanionBridge.start(applicationContext)
            CompanionBridge.sendHello()
            CompanionBridge.sendApps()
            Toast.makeText(
                this,
                if (CompanionBridge.isConnected) "Synced live to PC!" else "Waiting for PC bridge (:3899)…",
                Toast.LENGTH_SHORT
            ).show()
        }

        binding.btnNotifAccess.setOnClickListener {
            try {
                startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
            } catch (_: Throwable) {
                Toast.makeText(this, "Enable mexxz bugger in Notification Access.", Toast.LENGTH_SHORT).show()
            }
        }

        binding.btnSendClipboard.setOnClickListener {
            CompanionBridge.sendClipboardFromPhone()
        }

        binding.btnOpenWirelessAdb.setOnClickListener {
            try {
                startActivity(Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS))
            } catch (_: Throwable) {
                Toast.makeText(this, "Enable Developer options in Settings first.", Toast.LENGTH_SHORT).show()
            }
        }

        binding.btnKeyBack.setOnClickListener { runViaPc("input keyevent 4") }
        binding.btnKeyHome.setOnClickListener { runViaPc("input keyevent 3") }
        binding.btnKeyRecents.setOnClickListener { runViaPc("input keyevent 187") }

        binding.btnScreenshot.setOnClickListener {
            val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
            val dir = "/sdcard/Pictures/mexxz_bugger"
            runViaPc("mkdir -p $dir && screencap -p $dir/shot_$stamp.png && echo Saved: $dir/shot_$stamp.png")
        }

        binding.btnListApps.setOnClickListener {
            CompanionBridge.sendApps()
            runViaPc("pm list packages -3 | sed 's/package://' | sort")
        }

        binding.btnPresetBattery.setOnClickListener { runViaPc("dumpsys battery") }
        binding.btnPresetIp.setOnClickListener { runViaPc("ip -f inet addr show wlan0") }
        binding.btnPresetLogcat.setOnClickListener { runViaPc("logcat -d -t 40") }
        binding.btnPresetSize.setOnClickListener { runViaPc("wm size && wm density") }

        binding.btnRunCmd.setOnClickListener {
            val cmd = binding.etCommand.text.toString().trim()
            if (cmd.isNotEmpty()) runViaPc(cmd)
        }

        binding.etCommand.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_SEND) {
                val cmd = binding.etCommand.text.toString().trim()
                if (cmd.isNotEmpty()) runViaPc(cmd)
                true
            } else {
                false
            }
        }
    }

    private fun refreshStatus() {
        val ip = getLocalIpv4() ?: "offline"
        binding.tvNetworkInfo.text = "Device IP: $ip • No Shizuku required"

        val notifOn = CompanionBridge.isNotifAccessEnabled(this)
        binding.tvNotifBadge.text = if (notifOn) "● Notif Sync ON" else "● Notif Sync OFF"
        binding.tvNotifBadge.setTextColor(ContextCompat.getColor(this, if (notifOn) R.color.success else R.color.warn))
        updateBridgeUi(CompanionBridge.isConnected)
    }

    private fun updateBridgeUi(linked: Boolean) {
        binding.tvPcBridgeBadge.text = if (linked) "● PC Linked" else "● PC Offline"
        binding.tvPcBridgeBadge.setTextColor(ContextCompat.getColor(this, if (linked) R.color.success else R.color.muted))
    }

    private fun runViaPc(cmd: String) {
        appendOutput("$ $cmd")
        if (!CompanionBridge.isConnected) {
            appendOutput("[OFFLINE] Open mexxz_bugger.exe on PC to execute privileged commands.\n")
            return
        }
        CompanionBridge.requestPcShell(cmd)
    }

    private fun appendOutput(text: String) {
        val existing = binding.tvOutput.text.toString()
        val combined = if (existing.startsWith("Connected to PC")) text else "$text\n$existing"
        binding.tvOutput.text = combined.take(8000)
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
