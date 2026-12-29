package com.mexxz.bugger

import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.net.Inet4Address
import java.net.NetworkInterface
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private val BgObsidian = Color(0xFF070B14)
private val CardDark = Color(0xFF0F1625)
private val CardAlt = Color(0xFF162033)
private val BorderSlate = Color(0xFF1E293B)
private val Cyan = Color(0xFF06B6D4)
private val CyanBright = Color(0xFF22D3EE)
private val Emerald = Color(0xFF10B981)
private val Amber = Color(0xFFF59E0B)
private val TextMain = Color(0xFFF8FAFC)
private val TextMuted = Color(0xFF94A3B8)

class MainActivity : ComponentActivity() {

    private var bridgeLinked by mutableStateOf(false)
    private var notifEnabled by mutableStateOf(false)
    private var shellOutput by mutableStateOf("Ready. Commands run over PC ADB bridge (:3899) — zero Shizuku.")

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)

        CompanionBridge.setListeners(
            onStatus = { linked -> bridgeLinked = linked },
            onOutput = { text -> appendOutput(text) }
        )
        CompanionBridge.start(applicationContext)
        notifEnabled = CompanionBridge.isNotifAccessEnabled(this)

        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    primary = Cyan,
                    onPrimary = BgObsidian,
                    background = BgObsidian,
                    surface = CardDark,
                    onSurface = TextMain
                )
            ) {
                Surface(modifier = Modifier.fillMaxSize(), color = BgObsidian) {
                    MexxzCompanionScreen(
                        ipAddress = getLocalIpv4() ?: "offline",
                        bridgeLinked = bridgeLinked,
                        notifEnabled = notifEnabled,
                        shellOutput = shellOutput,
                        onSync = {
                            CompanionBridge.start(applicationContext)
                            CompanionBridge.sendHello()
                            CompanionBridge.sendApps()
                            Toast.makeText(
                                this,
                                if (CompanionBridge.isConnected) "Synced live to PC!" else "Waiting for PC bridge (:3899)…",
                                Toast.LENGTH_SHORT
                            ).show()
                        },
                        onNotifAccess = {
                            try {
                                startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
                            } catch (_: Throwable) {
                                Toast.makeText(this, "Enable mexxz bugger in Notification Access.", Toast.LENGTH_SHORT).show()
                            }
                        },
                        onSendClipboard = { CompanionBridge.sendClipboardFromPhone() },
                        onWirelessDebug = {
                            try {
                                startActivity(Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS))
                            } catch (_: Throwable) {
                                Toast.makeText(this, "Enable Developer options first.", Toast.LENGTH_SHORT).show()
                            }
                        },
                        onRunCmd = { cmd -> runViaPc(cmd) },
                        onListApps = {
                            CompanionBridge.sendApps()
                            runViaPc("pm list packages -3 | sed 's/package://' | sort")
                        },
                        onScreenshot = {
                            val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
                            val dir = "/sdcard/Pictures/mexxz_bugger"
                            runViaPc("mkdir -p $dir && screencap -p $dir/shot_$stamp.png && echo Saved: $dir/shot_$stamp.png")
                        }
                    )
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        notifEnabled = CompanionBridge.isNotifAccessEnabled(this)
        bridgeLinked = CompanionBridge.isConnected
        CompanionBridge.sendHello()
    }

    override fun onDestroy() {
        CompanionBridge.setListeners(null, null)
        super.onDestroy()
    }

    private fun runViaPc(cmd: String) {
        appendOutput("$ $cmd")
        if (!CompanionBridge.isConnected) {
            appendOutput("[OFFLINE] Open mexxz_bugger.exe on PC to run privileged commands.")
            return
        }
        CompanionBridge.requestPcShell(cmd)
    }

    private fun appendOutput(text: String) {
        shellOutput = if (shellOutput.startsWith("Ready.")) text else "$text\n$shellOutput".take(6000)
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

@Composable
private fun MexxzCompanionScreen(
    ipAddress: String,
    bridgeLinked: Boolean,
    notifEnabled: Boolean,
    shellOutput: String,
    onSync: () -> Unit,
    onNotifAccess: () -> Unit,
    onSendClipboard: () -> Unit,
    onWirelessDebug: () -> Unit,
    onRunCmd: (String) -> Unit,
    onListApps: () -> Unit,
    onScreenshot: () -> Unit
) {
    var cmdInput by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .statusBarsPadding()
            .navigationBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        // Hero Header Card (Jetpack Compose)
        Card(
            shape = RoundedCornerShape(18.dp),
            border = BorderStroke(1.dp, Cyan.copy(alpha = 0.65f)),
            colors = CardDefaults.cardColors(containerColor = Color.Transparent),
            modifier = Modifier
                .fillMaxWidth()
                .background(
                    Brush.linearGradient(listOf(Color(0xFF0E2A38), CardDark)),
                    RoundedCornerShape(18.dp)
                )
        ) {
            Column(modifier = Modifier.padding(18.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column {
                        Text("mexxz bugger", color = TextMain, fontSize = 26.sp, fontWeight = FontWeight.Bold)
                        Text(
                            "Compose Companion • Android ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT})",
                            color = CyanBright,
                            fontSize = 12.sp
                        )
                    }
                    StatusPill(
                        text = if (bridgeLinked) "● PC Linked" else "● PC Offline",
                        color = if (bridgeLinked) Emerald else TextMuted
                    )
                }

                Spacer(Modifier.height(10.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusPill(
                        text = if (notifEnabled) "● Notif Sync ON" else "● Notif Sync OFF",
                        color = if (notifEnabled) Emerald else Amber
                    )
                    StatusPill(text = "Bridge :3899", color = CyanBright)
                }

                Spacer(Modifier.height(10.dp))
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(BgObsidian, RoundedCornerShape(10.dp))
                        .padding(horizontal = 12.dp, vertical = 8.dp)
                ) {
                    Text(
                        "Device IP: $ipAddress  •  No Shizuku required",
                        color = Color(0xFFCBD5E1),
                        fontSize = 12.sp,
                        fontFamily = FontFamily.Monospace
                    )
                }
            }
        }

        // Sync Card
        SectionCard("COMPANION SYNC") {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = onSync,
                    modifier = Modifier.weight(1f).height(46.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Cyan, contentColor = BgObsidian)
                ) { Text("Sync to PC", fontWeight = FontWeight.Bold) }

                Button(
                    onClick = onNotifAccess,
                    modifier = Modifier.weight(1f).height(46.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CardAlt, contentColor = Emerald)
                ) { Text("Notif Access") }
            }
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = onSendClipboard,
                    modifier = Modifier.weight(1f).height(44.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CardAlt, contentColor = TextMain)
                ) { Text("Send Clipboard") }

                Button(
                    onClick = onWirelessDebug,
                    modifier = Modifier.weight(1f).height(44.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CardAlt, contentColor = CyanBright)
                ) { Text("Wireless Debug") }
            }
        }

        // Controls Card
        SectionCard("DEVICE CONTROLS (VIA PC ADB)") {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("◀ Back" to "input keyevent 4", "● Home" to "input keyevent 3", "■ Recents" to "input keyevent 187").forEach { (lbl, cmd) ->
                    Button(
                        onClick = { onRunCmd(cmd) },
                        modifier = Modifier.weight(1f).height(44.dp),
                        shape = RoundedCornerShape(11.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = CardAlt, contentColor = TextMain),
                        contentPadding = PaddingValues(4.dp)
                    ) { Text(lbl, fontSize = 13.sp) }
                }
            }
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = onScreenshot,
                    modifier = Modifier.weight(1f).height(44.dp),
                    shape = RoundedCornerShape(11.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Cyan, contentColor = BgObsidian)
                ) { Text("Screenshot", fontWeight = FontWeight.Bold) }

                Button(
                    onClick = onListApps,
                    modifier = Modifier.weight(1f).height(44.dp),
                    shape = RoundedCornerShape(11.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CardAlt, contentColor = TextMain)
                ) { Text("List Apps") }
            }
        }

        // Remote Shell Card
        SectionCard("REMOTE SHELL (OVER PC BRIDGE)") {
            Row(modifier = Modifier.horizontalScroll(rememberScrollState())) {
                listOf(
                    "Battery" to "dumpsys battery",
                    "IP Addr" to "ip -f inet addr show wlan0",
                    "Logcat" to "logcat -d -t 40",
                    "Size" to "wm size && wm density"
                ).forEach { (lbl, cmd) ->
                    TextButton(onClick = { onRunCmd(cmd) }) {
                        Text(lbl, color = CyanBright, fontSize = 12.sp)
                    }
                }
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedTextField(
                    value = cmdInput,
                    onValueChange = { cmdInput = it },
                    placeholder = { Text("dumpsys battery", color = TextMuted, fontFamily = FontFamily.Monospace) },
                    singleLine = true,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(12.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = Cyan,
                        unfocusedBorderColor = BorderSlate,
                        focusedContainerColor = CardAlt,
                        unfocusedContainerColor = CardAlt,
                        focusedTextColor = TextMain,
                        unfocusedTextColor = TextMain
                    )
                )
                Button(
                    onClick = { if (cmdInput.isNotBlank()) onRunCmd(cmdInput.trim()) },
                    modifier = Modifier.height(52.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Cyan, contentColor = BgObsidian)
                ) { Text("Run", fontWeight = FontWeight.Bold) }
            }
            Spacer(Modifier.height(10.dp))
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 120.dp)
                    .background(BgObsidian, RoundedCornerShape(12.dp))
                    .padding(12.dp)
            ) {
                Text(
                    shellOutput,
                    color = Color(0xFFA5F3FC),
                    fontFamily = FontFamily.Monospace,
                    fontSize = 11.sp,
                    lineHeight = 16.sp
                )
            }
        }
    }
}

@Composable
private fun SectionCard(title: String, content: @Composable ColumnScope.() -> Unit) {
    Card(
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = CardDark),
        border = BorderStroke(1.dp, BorderSlate),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text(
                title,
                color = TextMuted,
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = 0.8.sp,
                modifier = Modifier.padding(bottom = 10.dp)
            )
            content()
        }
    }
}

@Composable
private fun StatusPill(text: String, color: Color) {
    Box(
        modifier = Modifier
            .background(CardAlt, RoundedCornerShape(999.dp))
            .padding(horizontal = 12.dp, vertical = 5.dp)
    ) {
        Text(text, color = color, fontSize = 11.sp, fontWeight = FontWeight.Bold)
    }
}
