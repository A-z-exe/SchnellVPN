package com.schnellvpn.app

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp

/**
 * Happ-style indigo backdrop: vertical gradient, a soft violet glow behind the
 * hero area and subtle wave curves near the bottom. When [enabled] is false it
 * is just an empty Box.
 */
@Composable
fun GlassBackground(isDark: Boolean, enabled: Boolean, content: @Composable BoxScope.() -> Unit) {
    if (!enabled) {
        Box(Modifier.fillMaxSize(), content = content)
        return
    }

    val transition = rememberInfiniteTransition()
    val drift by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(16000, easing = LinearEasing), RepeatMode.Reverse)
    )

    val base = if (isDark) {
        listOf(Color(0xFF212164), Color(0xFF191950), Color(0xFF101036))
    } else {
        listOf(Color(0xFFF6F6FF), Color(0xFFEEF0FF), Color(0xFFE4E7FB))
    }
    val glow = if (isDark) Color(0xFF6C6BF5) else Color(0xFF8F8DFF)
    val wave = if (isDark) Color.White else Color(0xFF5B5BD6)

    Box(Modifier.fillMaxSize().background(Brush.verticalGradient(base))) {
        Canvas(Modifier.fillMaxSize()) {
            val w = size.width
            val h = size.height
            val d = drift
            // Soft violet glow behind the power hero.
            drawCircle(
                brush = Brush.radialGradient(
                    colors = listOf(
                        glow.copy(alpha = if (isDark) 0.34f else 0.20f),
                        Color.Transparent
                    ),
                    center = Offset(w * (0.5f + 0.04f * (d - 0.5f)), h * 0.28f),
                    radius = maxOf(w, h) * 0.62f
                ),
                radius = maxOf(w, h) * 0.62f,
                center = Offset(w * (0.5f + 0.04f * (d - 0.5f)), h * 0.28f)
            )
            // Subtle wave lines near the bottom, like the Happ main screen.
            for (index in 0 until 3) {
                val y0 = h * (0.62f + index * 0.11f)
                val path = Path().apply {
                    moveTo(-w * 0.05f, y0)
                    cubicTo(
                        w * 0.28f, y0 - h * (0.10f + 0.02f * d),
                        w * 0.62f, y0 + h * 0.06f,
                        w * 1.05f, y0 - h * 0.04f
                    )
                }
                drawPath(
                    path = path,
                    color = wave.copy(alpha = (if (isDark) 0.055f else 0.07f) * (3 - index) / 3f),
                    style = Stroke(width = 1.4.dp.toPx())
                )
            }
        }
        content()
    }
}

/**
 * Card surface. With [glass] on: translucent white gradient + bright edge (frosted-glass look).
 * Off: the original solid surface + border.
 */
fun Modifier.panel(
    colors: AppColors,
    glass: Boolean,
    isDark: Boolean,
    shape: Shape,
    solid: Color = colors.surface
): Modifier {
    return if (glass) {
        val top = if (isDark) 0.14f else 0.60f
        val bottom = if (isDark) 0.045f else 0.30f
        this
            .clip(shape)
            .background(
                Brush.linearGradient(listOf(Color.White.copy(alpha = top), Color.White.copy(alpha = bottom))),
                shape
            )
            .border(
                1.dp,
                Brush.linearGradient(
                    listOf(Color.White.copy(alpha = if (isDark) 0.34f else 0.95f), Color.White.copy(alpha = 0.06f))
                ),
                shape
            )
    } else {
        this
            .clip(shape)
            .background(solid, shape)
            .border(1.dp, colors.border, shape)
    }
}
