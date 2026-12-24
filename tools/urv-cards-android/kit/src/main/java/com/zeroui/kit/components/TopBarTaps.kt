package com.zeroui.kit.components

import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.AwaitPointerEventScope
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.onPlaced

/** Includes the outer edge of a touch target. */
private const val EdgePixel = 1f

/** Recognizes taps on the free area of a top bar: [bar] goes on the bar, the other modifiers on its slots. */
internal class TopBarTaps {
    private class Slot {
        var coordinates: LayoutCoordinates? = null
        val modifier: Modifier = Modifier.onPlaced { coordinates = it }
    }

    private val slots = List(3) { Slot() }
    private var barCoordinates: LayoutCoordinates? = null

    val navigationIcon: Modifier get() = slots[0].modifier
    val actions: Modifier get() = slots[1].modifier
    val bottomContent: Modifier get() = slots[2].modifier

    /** Calls [onTap] for a tap outside the slots, whether or not the bar consumes it. */
    fun bar(onTap: () -> Unit): Modifier = Modifier
        .onPlaced { barCoordinates = it }
        .pointerInput(this) {
            val minTouchHeight = viewConfiguration.minimumTouchTargetSize.height.toPx()
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                val free = !isOnSlot(down.position, minTouchHeight)
                val tapped = withTimeoutOrNull(viewConfiguration.longPressTimeoutMillis) { awaitTap(down) } ?: false
                if (free && tapped) onTap()
            }
        }

    /** True on a slot, including the enlarged touch target of controls lower than [minTouchHeight]. */
    private fun isOnSlot(position: Offset, minTouchHeight: Float): Boolean {
        val bar = barCoordinates?.takeIf { it.isAttached } ?: return false
        return slots.any { slot ->
            val coordinates = slot.coordinates?.takeIf { it.isAttached && it.size.width > 0 && it.size.height > 0 }
            if (coordinates == null) return@any false
            val bounds = bar.localBoundingBoxOf(coordinates, clipBounds = false)
            bounds.inflate(((minTouchHeight - bounds.height) / 2).coerceAtLeast(0f) + EdgePixel).contains(position)
        }
    }

    /** True when the pointer of [down] lifts without moving past the touch slop. */
    private suspend fun AwaitPointerEventScope.awaitTap(down: PointerInputChange): Boolean {
        while (true) {
            val change = awaitPointerEvent(PointerEventPass.Final).changes.firstOrNull { it.id == down.id }
            if (change == null || (change.position - down.position).getDistance() > viewConfiguration.touchSlop) return false
            if (!change.pressed) return true
        }
    }
}
