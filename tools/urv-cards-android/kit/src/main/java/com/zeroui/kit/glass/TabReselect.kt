package com.zeroui.kit.glass

import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection

/**
 * Reports taps on the tab that is already selected in a bar of [count] equal tabs.
 * Leaves the touches unconsumed; a drag past the touch slop is not a tap.
 */
@Composable
internal fun Modifier.tabReselect(
    count: Int,
    selected: () -> Int,
    onReselected: (index: Int) -> Unit,
    vertical: Boolean = false,
): Modifier {
    val currentSelected by rememberUpdatedState(selected)
    val currentOnReselected by rememberUpdatedState(onReselected)
    val mirrored = !vertical && LocalLayoutDirection.current == LayoutDirection.Rtl
    return pointerInput(count, vertical, mirrored) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
            val fraction = if (vertical) down.position.y / size.height else down.position.x / size.width
            val slot = (fraction * count).toInt().coerceIn(0, count - 1)
            val index = if (mirrored) count - 1 - slot else slot
            if (index != currentSelected()) return@awaitEachGesture
            while (true) {
                val change = awaitPointerEvent(PointerEventPass.Initial).changes.firstOrNull { it.id == down.id } ?: break
                if ((change.position - down.position).getDistance() > viewConfiguration.touchSlop) break
                if (!change.pressed) {
                    currentOnReselected(index)
                    break
                }
            }
        }
    }
}
