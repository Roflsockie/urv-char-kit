package com.zeroui.kit.glass

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.click
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipe
import androidx.compose.ui.test.v2.runComposeUiTest
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import com.zeroui.kit.components.Text
import com.zeroui.kit.theme.GlassMode
import com.zeroui.kit.theme.ThemeSettings
import com.zeroui.kit.theme.UiStyle
import com.zeroui.kit.theme.ZeroTheme
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

private const val Tabs = 3

/** Checks taps and drags on the Liquid Glass tab bars. */
@OptIn(ExperimentalTestApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class LiquidTabsTest {
    @Test
    fun bottomBarReportsTapsOnTheSelectedTab() = checkReselect(LayoutDirection.Ltr, vertical = false)

    @Test
    fun mirroredBottomBarReportsTapsOnTheSelectedTab() = checkReselect(LayoutDirection.Rtl, vertical = false)

    @Test
    fun railReportsTapsOnTheSelectedTab() = checkReselect(LayoutDirection.Ltr, vertical = true)

    private fun checkReselect(direction: LayoutDirection, vertical: Boolean) = runComposeUiTest {
        val reselected = mutableListOf<Int>()
        var selected by mutableIntStateOf(0)
        setContent {
            ZeroTheme(ThemeSettings(style = UiStyle.Miuix, glassMode = GlassMode.Liquid)) {
                CompositionLocalProvider(LocalLayoutDirection provides direction) {
                    TabsUnderTest(vertical, { selected }, { selected = it }, { reselected += it })
                }
            }
        }
        fun tap(index: Int) {
            onNodeWithTag("tabs").performTouchInput {
                val slot = if (direction == LayoutDirection.Rtl) Tabs - 1 - index else index
                val along = (slot + 0.5f) / Tabs
                click(if (vertical) Offset(centerX, height * along) else Offset(width * along, centerY))
            }
            waitForIdle()
        }

        tap(0)
        assertEquals(listOf(0), reselected)

        tap(2)
        assertEquals("Selected tab", 2, selected)
        assertEquals("Another tab", listOf(0), reselected)

        tap(2)
        assertEquals(listOf(0, 2), reselected)

        onNodeWithTag("tabs").performTouchInput {
            val along = if (direction == LayoutDirection.Rtl) 0.5f / Tabs else (Tabs - 0.5f) / Tabs
            if (vertical) swipe(Offset(centerX, height * along), center) else swipe(Offset(width * along, centerY), center)
        }
        waitForIdle()
        assertEquals("Drag", listOf(0, 2), reselected)
        assertEquals("Dragged to", 1, selected)
    }

    @Composable
    private fun TabsUnderTest(vertical: Boolean, selected: () -> Int, onSelect: (Int) -> Unit, onReselect: (Int) -> Unit) {
        val backdrop = checkNotNull(rememberLiquidBackdrop(always = true))
        val selectedTab = remember { selected }
        Box(Modifier.fillMaxSize()) {
            Box(Modifier.fillMaxSize().liquidSource(backdrop))
            if (vertical) {
                LiquidRailTabs(
                    selectedTabIndex = selectedTab,
                    onTabSelected = onSelect,
                    backdrop = backdrop,
                    tabsCount = Tabs,
                    modifier = Modifier.height(240.dp).testTag("tabs"),
                    onTabReselected = onReselect,
                ) {
                    repeat(Tabs) { LiquidRailTab(onClick = { onSelect(it) }) { Text("$it") } }
                }
            } else {
                LiquidBottomTabs(
                    selectedTabIndex = selectedTab,
                    onTabSelected = onSelect,
                    backdrop = backdrop,
                    tabsCount = Tabs,
                    modifier = Modifier.width(300.dp).testTag("tabs"),
                    onTabReselected = onReselect,
                ) {
                    repeat(Tabs) { LiquidBottomTab(onClick = { onSelect(it) }) { Text("$it") } }
                }
            }
        }
    }
}
