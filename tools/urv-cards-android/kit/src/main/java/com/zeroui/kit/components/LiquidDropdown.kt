package com.zeroui.kit.components

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.zeroui.kit.glass.LiquidPopupState
import com.zeroui.kit.glass.LocalLiquidPopups
import com.zeroui.kit.glass.LocalPopupBackdrop
import com.zeroui.kit.theme.ZeroTheme
import top.yukonga.miuix.kmp.basic.DropdownArrowEndAction
import top.yukonga.miuix.kmp.icon.MiuixIcons
import top.yukonga.miuix.kmp.icon.symbol.Ok
import top.yukonga.miuix.kmp.basic.BasicComponent as MiuixBasicComponent

private val ItemShape = RoundedCornerShape(18.dp)

/** Dropdown row whose option list is a Liquid Glass panel growing out of the selected value. */
@Composable
internal fun LiquidDropdownPreference(
    items: List<String>,
    selectedIndex: Int,
    onSelectedIndexChange: (Int) -> Unit,
    title: String,
    modifier: Modifier,
    summary: String?,
    startAction: @Composable (() -> Unit)?,
    insideMargin: PaddingValues,
    enabled: Boolean,
) {
    val colors = ZeroTheme.colors
    val haptic = LocalHapticFeedback.current
    val popups = LocalLiquidPopups.current
    val popup = remember { LiquidPopupState() }
    val backdrop = LocalPopupBackdrop.current?.backdrop
    val usable = enabled && items.isNotEmpty() && popups != null

    SideEffect {
        popup.backdrop = backdrop
        popup.onClosed = { popups?.entries?.remove(popup) }
        popup.content = {
            Spacer(Modifier.height(8.dp))
            items.forEachIndexed { index, item ->
                val selected = index == selectedIndex
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 8.dp)
                        .clip(ItemShape)
                        .clickable(enabled = popup.open) {
                            haptic.performHapticFeedback(HapticFeedbackType.Confirm)
                            onSelectedIndexChange(index)
                            popup.open = false
                        }
                        .padding(horizontal = 14.dp, vertical = 13.dp),
                ) {
                    Text(
                        text = item,
                        style = ZeroTheme.typography.body,
                        color = if (selected) ZeroTheme.colors.accent else ZeroTheme.colors.content,
                        modifier = Modifier.weight(1f),
                    )
                    if (selected) {
                        Icon(
                            imageVector = MiuixIcons.Symbol.Ok.vector(),
                            contentDescription = null,
                            tint = ZeroTheme.colors.accent,
                            modifier = Modifier.padding(start = 16.dp).size(18.dp),
                        )
                    } else {
                        Spacer(Modifier.padding(start = 16.dp).size(18.dp))
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
        }
    }
    DisposableEffect(popup) {
        onDispose { popups?.entries?.remove(popup) }
    }

    MiuixBasicComponent(
        modifier = modifier,
        insideMargin = insideMargin,
        title = title,
        summary = summary,
        startAction = startAction,
        enabled = usable,
        holdDownState = popup.open,
        onClick = if (usable) {
            {
                haptic.performHapticFeedback(HapticFeedbackType.ContextClick)
                popup.open = true
                if (popups != null && popup !in popups.entries) popups.entries.add(popup)
            }
        } else {
            null
        },
        endActions = {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier
                    .weight(1f, fill = false)
                    .onGloballyPositioned { popup.anchor = it.boundsInWindow() }
                    .graphicsLayer { alpha = (1f - popup.travel.value * 2.5f).coerceIn(0f, 1f) }
                    .padding(start = 10.dp, top = 4.dp, bottom = 4.dp),
            ) {
                items.getOrNull(selectedIndex)?.let { value ->
                    Text(
                        text = value,
                        style = ZeroTheme.typography.label,
                        color = colors.contentMuted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(end = 8.dp).weight(1f, fill = false),
                    )
                }
                DropdownArrowEndAction(actionColor = colors.contentMuted)
            }
        },
    )
}
