package com.zeroui.kit.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.BasicAlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SheetValue
import androidx.compose.material3.Surface
import androidx.compose.material3.rememberBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalContext
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.currentCompositionLocalContext
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import com.zeroui.kit.R
import com.zeroui.kit.glass.LocalCardGlass
import com.zeroui.kit.glass.LocalGlassHeader
import com.zeroui.kit.glass.LocalGlassWindow
import com.zeroui.kit.glass.LocalOverlayBackdrop
import com.zeroui.kit.glass.LocalOverlayHost
import com.zeroui.kit.glass.LocalLiquidIntensity
import com.zeroui.kit.glass.LocalLiquidWindow
import com.zeroui.kit.glass.LocalOverlayLiquid
import com.zeroui.kit.glass.LocalPopupBackdrop
import com.zeroui.kit.glass.LiquidWindowAction
import com.zeroui.kit.glass.PopupSource
import com.zeroui.kit.glass.liquidGlass
import com.zeroui.kit.glass.progressiveTop
import com.zeroui.kit.theme.ZeroTheme
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.backdrops.rememberCombinedBackdrop
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import top.yukonga.miuix.kmp.overlay.OverlayBottomSheet
import top.yukonga.miuix.kmp.overlay.OverlayDialog
import com.zeroui.kit.glass.isHyperGlass
import com.zeroui.kit.theme.DialogPosition
import com.zeroui.kit.theme.LocalDialogPosition
import com.zeroui.kit.theme.ProvideContentColor
import com.zeroui.kit.theme.isMaterial
import kotlinx.coroutines.CompletableDeferred
import top.yukonga.miuix.kmp.glass.GlassBottomSheet
import top.yukonga.miuix.kmp.glass.GlassBottomSheetDefaults
import top.yukonga.miuix.kmp.glass.GlassDialog
import top.yukonga.miuix.kmp.layout.BottomSheetDefaults
import top.yukonga.miuix.kmp.layout.DialogMotion
import top.yukonga.miuix.kmp.layout.SheetMotion
import androidx.compose.material3.Text as MaterialText
import top.yukonga.miuix.kmp.theme.LocalContentColor as MiuixLocalContentColor
import top.yukonga.miuix.kmp.window.WindowBottomSheet as MiuixWindowBottomSheet
import top.yukonga.miuix.kmp.window.WindowDialog as MiuixWindowDialog

/** True inside a Miuix dialog or sheet that has a window of its own. */
internal val LocalMiuixWindow = staticCompositionLocalOf { false }

/** Dialog controlled by [show]; [onDismissFinished] runs after the exit animation. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WindowDialog(
    show: Boolean,
    modifier: Modifier = Modifier,
    title: String? = null,
    summary: String? = null,
    onDismissRequest: (() -> Unit)? = null,
    onDismissFinished: (() -> Unit)? = null,
    content: @Composable () -> Unit,
) {
    if (!isMaterial()) {
        val largeScreen = if (LocalDialogPosition.current == DialogPosition.Center) true else null
        val hyper = isHyperGlass()
        if (hyper && LocalOverlayHost.current) {
            val locals = currentCompositionLocalContext
            GlassDialog(
                onDismissRequest = onDismissRequest ?: {},
                show = show,
                backdrop = LocalOverlayBackdrop.current?.layer,
                modifier = modifier,
                largeScreen = largeScreen,
                title = title,
                summary = summary,
                onDismissFinished = onDismissFinished,
            ) {
                GlassWindowContent(locals) {
                    HighRefreshRateEffect()
                    content()
                }
            }
            return
        }
        val liquid = LocalOverlayLiquid.current
        if (liquid != null && LocalOverlayHost.current && !LocalMiuixWindow.current) {
            val locals = currentCompositionLocalContext
            val intensity = LocalLiquidIntensity.current
            val tint = ZeroTheme.colors.card.copy(alpha = LiquidWindowTint)
            OverlayDialog(
                show = show,
                modifier = modifier,
                title = title,
                summary = summary,
                onDismissRequest = onDismissRequest,
                onDismissFinished = onDismissFinished,
                largeScreen = largeScreen,
                surface = {
                    val shape = RoundedCornerShape(cornerRadius)
                    Modifier.liquidGlass(liquid, { shape }, tint, blurRadius = LiquidWindowBlur, intensity = intensity)
                },
            ) {
                LiquidWindowContent(locals, content)
            }
            return
        }
        MiuixWindowDialog(
            show = show,
            modifier = modifier,
            title = title,
            summary = summary,
            onDismissRequest = onDismissRequest,
            onDismissFinished = onDismissFinished,
            largeScreen = largeScreen,
            motion = if (hyper) DialogMotion.Glass else DialogMotion.Default,
            content = {
                HighRefreshRateEffect()
                CompositionLocalProvider(LocalMiuixWindow provides true, content = content)
            },
        )
        return
    }
    // BasicAlertDialog has no exit animation to wait for, so "finished" is reported
    // as soon as show drops. wasShown keeps it from firing on the first composition.
    var wasShown by remember { mutableStateOf(false) }
    val finished by rememberUpdatedState(onDismissFinished)
    LaunchedEffect(show) {
        if (show) {
            wasShown = true
        } else if (wasShown) {
            wasShown = false
            finished?.invoke()
        }
    }
    if (!show) return
    BasicAlertDialog(onDismissRequest = { onDismissRequest?.invoke() }, modifier = modifier) {
        Surface(
            shape = RoundedCornerShape(28.dp),
            color = MaterialTheme.colorScheme.surfaceContainerHigh,
            tonalElevation = 6.dp,
        ) {
            ProvideContentColor(MaterialTheme.colorScheme.onSurface) {
                HighRefreshRateEffect()
                Column(modifier = Modifier.padding(24.dp)) {
                    if (!title.isNullOrEmpty()) {
                        MaterialText(
                            text = title,
                            style = MaterialTheme.typography.headlineSmall,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                        Spacer(Modifier.height(16.dp))
                    }
                    if (!summary.isNullOrEmpty()) {
                        MaterialText(
                            text = summary,
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Spacer(Modifier.height(16.dp))
                    }
                    content()
                }
            }
        }
    }
}

/**
 * Bottom sheet controlled by [show]; [onDismissFinished] runs after the exit animation.
 *
 * @param fullWidth Lets the content reach the side edges of the sheet.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WindowBottomSheet(
    show: Boolean,
    modifier: Modifier = Modifier,
    title: String? = null,
    startAction: @Composable (() -> Unit)? = null,
    endAction: @Composable (() -> Unit)? = null,
    onDismissRequest: (() -> Unit)? = null,
    onDismissFinished: (() -> Unit)? = null,
    allowDismiss: Boolean = true,
    fullWidth: Boolean = false,
    content: @Composable () -> Unit,
) {
    if (!isMaterial()) {
        val hyper = isHyperGlass()
        if (hyper && LocalOverlayHost.current) {
            val locals = currentCompositionLocalContext
            val glassMargin = GlassBottomSheetDefaults.InsideMargin
            GlassBottomSheet(
                insideMargin = if (fullWidth) DpSize(0.dp, glassMargin.height) else glassMargin,
                onDismissRequest = onDismissRequest ?: {},
                show = show,
                backdrop = LocalOverlayBackdrop.current?.layer,
                modifier = modifier,
                allowDismiss = allowDismiss,
                title = title,
                startAction = startAction?.let { action -> { GlassWindowContent(locals, header = true, content = action) } },
                endAction = endAction?.let { action -> { GlassWindowContent(locals, header = true, content = action) } },
                onDismissFinished = onDismissFinished,
            ) {
                GlassWindowContent(locals) {
                    HighRefreshRateEffect()
                    content()
                }
            }
            return
        }
        val sheetMargin = BottomSheetDefaults.insideMargin
        val insideMargin = if (fullWidth) DpSize(0.dp, sheetMargin.height) else sheetMargin
        val liquid = LocalOverlayLiquid.current
        if (liquid != null && LocalOverlayHost.current && !LocalMiuixWindow.current) {
            val locals = currentCompositionLocalContext
            val intensity = LocalLiquidIntensity.current
            val tint = ZeroTheme.colors.page.copy(alpha = LiquidWindowTint)
            OverlayBottomSheet(
                insideMargin = insideMargin,
                show = show,
                modifier = modifier,
                title = title,
                startAction = startAction?.let { action -> { LiquidWindowAction(action) } },
                endAction = endAction?.let { action -> { LiquidWindowAction(action) } },
                onDismissRequest = onDismissRequest,
                onDismissFinished = onDismissFinished,
                allowDismiss = allowDismiss,
                surface = {
                    val shape = RoundedCornerShape(topStart = cornerRadius, topEnd = cornerRadius)
                    Modifier.liquidGlass(liquid, { shape }, tint, blurRadius = LiquidWindowBlur, intensity = intensity)
                },
            ) {
                LiquidWindowContent(locals, content)
            }
            return
        }
        MiuixWindowBottomSheet(
            insideMargin = insideMargin,
            show = show,
            modifier = modifier,
            title = title,
            startAction = startAction,
            endAction = endAction,
            onDismissRequest = onDismissRequest,
            onDismissFinished = onDismissFinished,
            allowDismiss = allowDismiss,
            motion = if (hyper) SheetMotion.Glass else SheetMotion.Default,
        ) {
            HighRefreshRateEffect()
            CompositionLocalProvider(LocalMiuixWindow provides true, content = content)
        }
        return
    }
    val sheetState = rememberBottomSheetState(
        initialValue = SheetValue.Hidden,
        enabledValues = setOf(SheetValue.Hidden, SheetValue.Expanded),
    )
    var visible by remember { mutableStateOf(false) }
    val finished by rememberUpdatedState(onDismissFinished)
    LaunchedEffect(show) {
        if (show) {
            visible = true
        } else if (visible) {
            // Leave the composition only after the slide down has played; dropping
            // the sheet at once would cut the animation.
            sheetState.hide()
            visible = false
            finished?.invoke()
        }
    }
    if (!visible) return
    ModalBottomSheet(
        onDismissRequest = { if (allowDismiss) onDismissRequest?.invoke() },
        modifier = modifier,
        sheetState = sheetState,
        containerColor = MaterialTheme.colorScheme.surfaceContainerLow,
    ) {
        ProvideContentColor(MaterialTheme.colorScheme.onSurface) {
            HighRefreshRateEffect()
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .navigationBarsPadding()
                    .padding(horizontal = if (fullWidth) 0.dp else 24.dp)
                    .padding(bottom = if (fullWidth) 0.dp else 16.dp),
            ) {
                if (title != null || startAction != null || endAction != null) {
                    Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.weight(1f), contentAlignment = Alignment.CenterStart) { startAction?.invoke() }
                        if (title != null) {
                            MaterialText(
                                text = title,
                                style = MaterialTheme.typography.titleLarge,
                                color = MaterialTheme.colorScheme.onSurface,
                                textAlign = TextAlign.Center,
                            )
                        }
                        Box(Modifier.weight(1f), contentAlignment = Alignment.CenterEnd) { endAction?.invoke() }
                    }
                    Spacer(Modifier.height(16.dp))
                }
                content()
            }
        }
    }
}

/** Content of a HyperOS 4 glass window with the locals of its call site and the window's content color. */
@Composable
private fun GlassWindowContent(
    locals: CompositionLocalContext,
    header: Boolean = false,
    content: @Composable () -> Unit,
) {
    val contentColor = MiuixLocalContentColor.current
    CompositionLocalProvider(locals) {
        CompositionLocalProvider(
            MiuixLocalContentColor provides contentColor,
            LocalGlassWindow provides true,
            LocalGlassHeader provides header,
            LocalCardGlass provides null,
            content = content,
        )
    }
}

/** Content of a Liquid Glass window with the locals of its call site and the window's content color. */
@Composable
private fun LiquidWindowContent(locals: CompositionLocalContext, content: @Composable () -> Unit) {
    val contentColor = MiuixLocalContentColor.current
    CompositionLocalProvider(locals) {
        CompositionLocalProvider(
            MiuixLocalContentColor provides contentColor,
            LocalLiquidWindow provides true,
            LocalCardGlass provides null,
        ) {
            HighRefreshRateEffect()
            val screen = LocalOverlayLiquid.current
            val own = rememberLayerBackdrop()
            val popups = if (screen == null) null else rememberCombinedBackdrop(screen.layer, own)
            CompositionLocalProvider(LocalPopupBackdrop provides popups?.let(::PopupSource)) {
                Column(Modifier.fillMaxWidth().layerBackdrop(own).progressiveTop()) { content() }
            }
        }
    }
}

private const val LiquidWindowTint = 0.66f
private val LiquidWindowBlur = 20.dp

/** Closes a managed window and runs an action after its exit animation. */
@Stable
class WindowCloser internal constructor(private val request: (() -> Unit) -> Unit) {
    /** Starts the exit animation and runs [then] when it ends. */
    fun close(then: () -> Unit = {}) = request(then)
}

/**
 * Visibility holder of a managed window.
 * An `if (visible) Dialog()` call site removes the dialog the instant its flag flips,
 * which skips the exit animation. This holds its own flag, plays the exit first and
 * only then tells the caller.
 */
@Stable
private class ManagedPresence(private val onDismiss: () -> Unit) {
    var show by mutableStateOf(true)
        private set
    private var pending: (() -> Unit)? = null

    val closer = WindowCloser { then ->
        // A second tap during the exit animation must not replace the pending action.
        if (show) {
            pending = then
            show = false
        }
    }

    fun dismiss() = closer.close(onDismiss)

    fun finished() {
        val action = pending ?: onDismiss
        pending = null
        action()
    }
}

@Composable
private fun rememberManagedPresence(onDismiss: () -> Unit): ManagedPresence {
    val current by rememberUpdatedState(onDismiss)
    return remember { ManagedPresence { current() } }
}

/** Dialog for `if (visible)` call sites; it owns its enter and exit animation. */
@Composable
fun ManagedDialog(
    onDismiss: () -> Unit,
    title: String? = null,
    summary: String? = null,
    dismissible: Boolean = true,
    content: @Composable WindowCloser.() -> Unit,
) {
    val presence = rememberManagedPresence(onDismiss)
    WindowDialog(
        show = presence.show,
        title = title,
        summary = summary,
        onDismissRequest = if (dismissible) ({ presence.dismiss() }) else null,
        onDismissFinished = { presence.finished() },
    ) {
        presence.closer.content()
    }
}

/** Bottom sheet for `if (visible)` call sites; it owns its enter and exit animation. */
@Composable
fun ManagedBottomSheet(
    onDismiss: () -> Unit,
    title: String? = null,
    dismissible: Boolean = true,
    fullWidth: Boolean = false,
    content: @Composable WindowCloser.() -> Unit,
) {
    val presence = rememberManagedPresence(onDismiss)
    WindowBottomSheet(
        show = presence.show,
        title = title,
        onDismissRequest = { presence.dismiss() },
        onDismissFinished = { presence.finished() },
        allowDismiss = dismissible,
        fullWidth = fullWidth,
    ) {
        presence.closer.content()
    }
}

/** Equal-width cancel and confirm buttons. */
@Composable
fun DialogButtons(
    confirmText: String,
    onConfirm: () -> Unit,
    onCancel: () -> Unit,
    modifier: Modifier = Modifier,
    cancelText: String = stringResource(R.string.cancel),
    confirmEnabled: Boolean = true,
) {
    Row(modifier = modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        TextButton(text = cancelText, onClick = onCancel, modifier = Modifier.weight(1f))
        TextButton(
            text = confirmText,
            onClick = onConfirm,
            enabled = confirmEnabled,
            variant = ButtonVariant.Primary,
            modifier = Modifier.weight(1f),
        )
    }
}

/** Confirmation dialog for `if (visible)` call sites. */
@Composable
fun ConfirmDialog(
    title: String,
    message: String,
    confirmText: String = stringResource(R.string.ok),
    onDismiss: () -> Unit,
    onConfirm: () -> Unit,
) {
    ManagedDialog(onDismiss = onDismiss, title = title, summary = message) {
        DialogButtons(
            confirmText = confirmText,
            onConfirm = { close(onConfirm) },
            onCancel = { close(onDismiss) },
        )
    }
}

/** Text of a confirmation request. */
data class ConfirmRequest(
    val title: String,
    val message: String? = null,
    val confirmText: String,
)

/** Suspending confirmation requests, rendered by [ConfirmDialogHost]. */
@Stable
class ConfirmDialogState {
    internal var active by mutableStateOf<ActiveConfirm?>(null)
        private set

    /** Shows [request] and returns true when the user confirms. */
    suspend fun confirm(request: ConfirmRequest): Boolean {
        val answer = CompletableDeferred<Boolean>()
        val entry = ActiveConfirm(request, answer)
        // Only one dialog fits on screen. A newer request answers the older one with
        // "no" so its caller is not left suspended forever.
        active?.answer?.complete(false)
        active = entry
        try {
            return answer.await()
        } finally {
            // Also reached on cancellation, e.g. the caller's scope left the screen.
            if (active === entry) active = null
        }
    }
}

internal class ActiveConfirm(
    val request: ConfirmRequest,
    val answer: CompletableDeferred<Boolean>,
)

/** Renders the active request of [state]. */
@Composable
fun ConfirmDialogHost(state: ConfirmDialogState) {
    val entry = state.active ?: return
    ManagedDialog(
        onDismiss = { entry.answer.complete(false) },
        title = entry.request.title,
        summary = entry.request.message,
    ) {
        DialogButtons(
            confirmText = entry.request.confirmText,
            onConfirm = { close { entry.answer.complete(true) } },
            onCancel = { close { entry.answer.complete(false) } },
        )
    }
}
