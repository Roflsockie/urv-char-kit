package com.zeroui.kit.components

import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.click
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeDown
import androidx.compose.ui.test.v2.runComposeUiTest
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import com.zeroui.kit.theme.GlassMode
import com.zeroui.kit.theme.ThemeSettings
import com.zeroui.kit.theme.TopBarStyle
import com.zeroui.kit.theme.UiStyle
import com.zeroui.kit.theme.ZeroTheme
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** Checks the page frame in both styles. */
@OptIn(ExperimentalTestApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class PageTest {
    @Test
    fun contentPinnedUnderTheTitleShowsInEveryStyle() {
        for (style in UiStyle.entries) {
            runComposeUiTest {
                setContent {
                    ZeroTheme(ThemeSettings(style = style)) {
                        ZeroPageFrame(title = "Title", topBarBottom = { Text("Pinned") }) { Text("Body") }
                    }
                }
                onNodeWithText("Pinned").assertIsDisplayed()
            }
        }
    }

    @Test
    fun tappingTheTopBarScrollsToTheTopInEveryStyle() {
        for (settings in topBarVariants()) {
            var scrolls = 0
            var backs = 0
            var actions = 0
            runComposeUiTest {
                setContent {
                    ZeroTheme(settings) {
                        ZeroPageFrame(
                            title = "Title",
                            onBack = { backs++ },
                            actions = {
                                IconButton(onClick = { actions++ }, modifier = Modifier.testTag("action")) { Text("A") }
                            },
                            onScrollToTop = { scrolls++ },
                            topBarBottom = { Text("Pinned") },
                        ) { Text("Body") }
                    }
                }
                onNodeWithContentDescription("Back").performClick()
                onNodeWithTag("action").performClick()
                onNodeWithText("Pinned").performTouchInput { click() }
                waitForIdle()
                assertEquals("Back in $settings", 1, backs)
                assertEquals("Action in $settings", 1, actions)
                assertEquals("Controls in $settings", 0, scrolls)

                onAllNodesWithText("Title").onFirst().performTouchInput { click() }
                waitForIdle()
                assertEquals("Title in $settings", 1, scrolls)

                val back = onNodeWithContentDescription("Back").fetchSemanticsNode().boundsInRoot
                backs = 0
                scrolls = 0
                onRoot().performTouchInput { click(Offset(back.right + 2f, back.center.y)) }
                waitForIdle()
                assertTrue("Edge of the back button in $settings", backs + scrolls <= 1)

                scrolls = 0
                onAllNodesWithText("Title").onFirst().performTouchInput { swipeDown() }
                waitForIdle()
                assertEquals("Drag in $settings", 0, scrolls)
            }
        }
    }

    private fun topBarVariants(): List<ThemeSettings> = TopBarStyle.entries.flatMap { bar ->
        GlassMode.entries.map { ThemeSettings(style = UiStyle.Miuix, glassMode = it, topBar = bar) } +
            ThemeSettings(style = UiStyle.Material, topBar = bar)
    }

    @Test
    fun readablePaddingCentersContentInWideWindows() {
        val padding = PaddingValues(top = 10.dp, bottom = 20.dp)
        val narrow = readablePadding(padding, available = 360.dp)
        val wide = readablePadding(padding, available = 920.dp)
        assertEquals(0.dp, narrow.calculateLeftPadding(LayoutDirection.Ltr))
        assertEquals(100.dp, wide.calculateLeftPadding(LayoutDirection.Ltr))
        assertEquals(100.dp, wide.calculateRightPadding(LayoutDirection.Ltr))
        assertEquals(10.dp, wide.calculateTopPadding())
        assertEquals(20.dp, wide.calculateBottomPadding())
    }
}
