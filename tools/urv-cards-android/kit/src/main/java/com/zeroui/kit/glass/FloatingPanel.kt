package com.zeroui.kit.glass

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Stable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.kyant.shapes.RoundedRectangle
import com.zeroui.kit.theme.LocalBlurEnabled
import com.zeroui.kit.theme.ZeroTheme
import com.zeroui.kit.theme.isMaterial
import top.yukonga.miuix.kmp.glass.glassPanel
import top.yukonga.miuix.kmp.material.GlassDefaults
import top.yukonga.miuix.kmp.material.GlassEdgeStrokes
import top.yukonga.miuix.kmp.material.GlassMaterials
import top.yukonga.miuix.kmp.material.GlassShadows
import top.yukonga.miuix.kmp.material.GlassShape

/** Material drawn by [FloatingPanel]. */
enum class PanelMaterial { Solid, Frosted, Liquid, Hyper }

/** Recording of the content under floating panels, in the material selected by the theme. */
@Stable
class PanelBackdrop internal constructor(
    val material: PanelMaterial,
    internal val blurLayer: BlurBackdrop?,
    internal val liquid: LiquidBackdrop?,
)

/** Sampling source for [FloatingPanel]; follows the glass mode of the theme. */
@Composable
fun rememberPanelBackdrop(): PanelBackdrop {
    val material = when {
        isMaterial() || !shaderUsable() -> PanelMaterial.Solid
        isHyperGlass() -> PanelMaterial.Hyper
        isLiquidEnabled() -> PanelMaterial.Liquid
        LocalBlurEnabled.current -> PanelMaterial.Frosted
        else -> PanelMaterial.Solid
    }
    val blur = when (material) {
        PanelMaterial.Hyper -> rememberHyperBackdrop()
        PanelMaterial.Frosted -> rememberBlurBackdrop()
        else -> null
    }
    val liquid = if (material == PanelMaterial.Liquid) rememberLiquidBackdrop() else null
    return remember(material, blur, liquid) { PanelBackdrop(material, blur, liquid) }
}

/** Records this content for the panels drawn over it. */
fun Modifier.panelSource(backdrop: PanelBackdrop): Modifier =
    blurSource(backdrop.blurLayer).liquidSource(backdrop.liquid)

/**
 * Floating rounded surface over content recorded with [panelSource].
 * Draws the HyperOS 4 glass, Liquid Glass, frosted blur or a solid fill.
 */
@Composable
fun FloatingPanel(
    backdrop: PanelBackdrop,
    modifier: Modifier = Modifier,
    cornerRadius: Dp = 28.dp,
    content: @Composable BoxScope.() -> Unit,
) {
    val dark = ZeroTheme.isDark
    val surface = ZeroTheme.colors.card
    val surfaceModifier = when (backdrop.material) {
        PanelMaterial.Hyper -> {
            val shape = remember(cornerRadius) { GlassShape(cornerRadius) }
            Modifier.glassPanel(
                backdrop = backdrop.blurLayer?.layer,
                shape = shape,
                style = GlassDefaults.style(dark),
                material = GlassMaterials.puredThinGlass(dark),
                stroke = GlassEdgeStrokes.forTheme(dark),
                shadow = GlassShadows.Float,
                shading = false,
                fallback = Modifier.clip(RoundedRectangle(cornerRadius)).background(surface),
            )
        }
        PanelMaterial.Liquid -> {
            val shape = remember(cornerRadius) { RoundedRectangle(cornerRadius) }
            Modifier.liquidGlass(
                backdrop = backdrop.liquid,
                shape = { shape },
                tint = surface.copy(alpha = LiquidTintAlpha),
                intensity = LocalLiquidIntensity.current,
            )
        }
        PanelMaterial.Frosted -> {
            val shape = remember(cornerRadius) { RoundedRectangle(cornerRadius) }
            Modifier
                .frostedGlass(backdrop.blurLayer, shape, tint = surface.copy(alpha = FrostedTintAlpha))
                .frostedEdge(backdrop.blurLayer, shape, dark)
                .clip(shape)
        }
        PanelMaterial.Solid -> {
            val shape = remember(cornerRadius) { RoundedRectangle(cornerRadius) }
            Modifier
                .shadow(SolidElevation, shape)
                .clip(shape)
                .background(surface)
        }
    }
    Box(modifier = modifier.then(surfaceModifier), content = content)
}

private const val LiquidTintAlpha = 0.45f
private const val FrostedTintAlpha = 0.6f
private val SolidElevation = 6.dp
