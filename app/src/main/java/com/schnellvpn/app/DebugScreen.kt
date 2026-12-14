package com.schnellvpn.app

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * Diagnostics screen: collects and displays a support-ready report.
 * Users can share it via the system share sheet (Telegram, email, etc.)
 * or copy it to clipboard.
 */
@Composable
fun DebugScreen(
    colors: AppColors,
    isDark: Boolean,
    glass: Boolean,
    onBack: () -> Unit
) {
    val context = LocalContext.current
    var reportText by remember { mutableStateOf<String?>(null) }
    var copied by remember { mutableStateOf(false) }

    GlassBackground(isDark = isDark, enabled = glass) {
    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(20.dp)
    ) {
        // Header
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("⚙ Diagnostics", color = colors.text, fontSize = 20.sp, fontWeight = FontWeight.Bold)
            Box(
                Modifier
                    .size(36.dp)
                    .panel(colors, glass, isDark, RoundedCornerShape(11.dp), solid = colors.surface2)
                    .clickable { onBack() },
                contentAlignment = Alignment.Center
            ) {
                Text("←", color = colors.textDim, fontSize = 16.sp)
            }
        }

        Spacer(Modifier.height(16.dp))

        // "Collect" button
        Box(
            Modifier
                .fillMaxWidth()
                .background(colors.accent, RoundedCornerShape(14.dp))
                .clickable {
                    val lastConfig = VpnStatus.lastXrayConfig()
                    val report = DebugCollector.buildReport(context, lastConfig)
                    reportText = DebugCollector.formatForSharing(report)
                }
                .padding(16.dp)
        ) {
            Text(
                "📋 Collect Diagnostics",
                color = Color(0xFF0A1226),
                fontSize = 15.sp,
                fontWeight = FontWeight.Bold
            )
        }

        Spacer(Modifier.height(12.dp))

        // Quick status summary
        val connected = VpnStatus.isConnected.value
        val flowing = VpnStatus.dataFlowing.value
        val latency = VpnStatus.tunnelLatencyMs.value
        val lastErr = VpnStatus.lastError.value
        val link = VpnStatus.currentServerLink.value

        Column(
            Modifier
                .fillMaxWidth()
                .panel(colors, glass, isDark, RoundedCornerShape(14.dp))
                .padding(14.dp)
        ) {
            Text("Current Status", color = colors.textDim, fontSize = 12.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(8.dp))
            StatusLine(colors, "Connected", if (connected) "✅ Yes" else "❌ No")
            StatusLine(colors, "Data flowing", if (flowing) "✅ Yes" else "❌ No")
            StatusLine(colors, "Tunnel latency", if (latency > 0) "${latency}ms" else "—")
            StatusLine(colors, "Last error", lastErr ?: "None")
            if (link != null) StatusLine(colors, "Server", DebugCollector.formatForSharingLink(link))
        }

        if (reportText != null) {
            val text = reportText ?: ""
            Spacer(Modifier.height(14.dp))

            // Share + Copy buttons
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(
                    Modifier
                        .weight(1f)
                        .background(colors.accent, RoundedCornerShape(12.dp))
                        .clickable {
                            val share = Intent(Intent.ACTION_SEND).apply {
                                type = "text/plain"
                                putExtra(Intent.EXTRA_SUBJECT, "SchnellVPN Diagnostics")
                                putExtra(Intent.EXTRA_TEXT, text)
                            }
                            context.startActivity(Intent.createChooser(share, "Share diagnostics").apply {
                                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            })
                        }
                        .padding(12.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text("📤 Share Report", color = Color(0xFF0A1226), fontSize = 13.sp, fontWeight = FontWeight.Bold)
                }
                Box(
                    Modifier
                        .weight(1f)
                        .background(colors.surface2, RoundedCornerShape(12.dp))
                        .border(1.dp, colors.border, RoundedCornerShape(12.dp))
                        .clickable {
                            context.getSystemService(android.content.ClipboardManager::class.java)?.let {
                                val clip = android.content.ClipData.newPlainText("schnellvpn_debug", text)
                                it.setPrimaryClip(clip)
                            }
                            copied = true
                        }
                        .padding(12.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        if (copied) "✅ Copied" else "📋 Copy to Clipboard",
                        color = if (copied) colors.accent else colors.text,
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Bold
                    )
                }
            }

            Spacer(Modifier.height(10.dp))

            // Report preview (collapsed by default)
            var expanded by remember { mutableStateOf(false) }
            Box(
                Modifier
                    .fillMaxWidth()
                    .panel(colors, glass, isDark, RoundedCornerShape(14.dp))
                    .clickable { expanded = !expanded }
                    .padding(14.dp)
            ) {
                Column {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(
                            "Full Report (${text.length} chars)",
                            color = colors.text, fontSize = 13.sp, fontWeight = FontWeight.Medium
                        )
                        Text(
                            if (expanded) "▲" else "▼",
                            color = colors.textDim, fontSize = 14.sp
                        )
                    }
                    if (expanded) {
                        Spacer(Modifier.height(8.dp))
                        Text(
                            text,
                            color = colors.textDim,
                            fontSize = 10.sp,
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(colors.surface2, RoundedCornerShape(8.dp))
                                .padding(10.dp)
                        )
                    }
                }
            }
        }

        Spacer(Modifier.height(20.dp))

        // Bot link
        Row(
            Modifier
                .fillMaxWidth()
                .padding(vertical = 8.dp)
                .clickable {
                    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(BOT_URL)))
                },
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text("🐦 Send to Support Bot", color = colors.textDim, fontSize = 13.sp)
            Text("@SchnellVPN_Support_bot", color = colors.accent, fontSize = 13.sp, fontWeight = FontWeight.Bold)
        }
    }
    }
}

@Composable
private fun StatusLine(colors: AppColors, label: String, value: String) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, color = colors.textDim, fontSize = 12.sp)
        Text(value, color = colors.text, fontSize = 12.sp)
    }
}
