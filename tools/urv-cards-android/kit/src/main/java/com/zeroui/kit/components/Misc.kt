package com.zeroui.kit.components

import androidx.compose.foundation.background
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.draw.clip
import androidx.compose.ui.Alignment
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.layout.calculateStartPadding
import androidx.compose.foundation.layout.calculateEndPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.zeroui.kit.glass.LiquidSegmentedRow
import com.zeroui.kit.glass.isHyperGlass
import com.zeroui.kit.glass.isLiquidEnabled
import com.zeroui.kit.theme.ZeroTheme
import com.zeroui.kit.theme.isMaterial
import top.yukonga.miuix.kmp.basic.SmallTitleDefaults
import top.yukonga.miuix.kmp.basic.TabRowDefaults
import top.yukonga.miuix.kmp.glass.GlassScrollableTabRow
import top.yukonga.miuix.kmp.glass.GlassTabRow
import top.yukonga.miuix.kmp.glass.GlassTabRowDefaults
import androidx.compose.material3.Text as MaterialText
import top.yukonga.miuix.kmp.basic.SmallTitle as MiuixSmallTitle
import top.yukonga.miuix.kmp.basic.TabRow as MiuixTabRow
import top.yukonga.miuix.kmp.basic.Text as MiuixText

/** Group heading above a card. */
@Composable
fun SectionTitle(
    text: String,
    modifier: Modifier = Modifier,
    insideMargin: PaddingValues = SmallTitleDefaults.InsideMargin,
) {
    if (isMaterial()) {
        MaterialText(
            text = text,
            modifier = modifier
                .semantics { heading() }
                .padding(top = 8.dp)
                .padding(insideMargin),
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.primary,
        )
    } else {
        MiuixSmallTitle(text = text, modifier = modifier.semantics { heading() }, insideMargin = insideMargin)
    }
}

/** Largest tab count laid out with equal widths in the HyperOS 4 glass style. */
private const val GlassTabRowMaxTabs = 4

/** Segmented tab selector; scrolling tabs pass under [contentPadding] up to the edges of the row. */
@Composable
fun TabRow(
    tabs: List<String>,
    selectedTabIndex: Int,
    onTabSelected: (Int) -> Unit,
    modifier: Modifier = Modifier,
    contentPadding: PaddingValues = PaddingValues(),
) {
    if (isHyperGlass()) {
        BoxWithConstraints(modifier = modifier.padding(contentPadding)) {
            val measurer = rememberTextMeasurer()
            val style = ZeroTheme.typography.label
            val density = LocalDensity.current
            val slotPx = with(density) {
                ((maxWidth - GlassTabRowDefaults.TabGap * (tabs.size - 1)) / tabs.size.coerceAtLeast(1) -
                    GlassTabRowDefaults.TabPaddingHorizontal * 2).toPx()
            }
            val fits = remember(tabs, slotPx, style) {
                tabs.all { measurer.measure(it, style, maxLines = 1).size.width <= slotPx }
            }
            if (tabs.size > GlassTabRowMaxTabs || !fits) {
                GlassScrollableTabRow(
                    tabs = tabs,
                    selectedIndex = selectedTabIndex,
                    onSelect = onTabSelected,
                    backdrop = null,
                )
            } else {
                GlassTabRow(
                    tabs = tabs,
                    selectedIndex = selectedTabIndex,
                    onSelect = onTabSelected,
                    backdrop = null,
                )
            }
        }
        return
    }
    val measurer = rememberTextMeasurer()
    val density = LocalDensity.current
    if (isLiquidEnabled() && tabs.size in 2..LiquidSegmentMaxTabs) {
        BoxWithConstraints(modifier = modifier.fillMaxWidth().padding(contentPadding)) {
            val style = ZeroTheme.typography.label
            val slot = with(density) { (maxWidth / tabs.size - 20.dp).toPx() }
            val fits = remember(tabs, slot, style) {
                tabs.all { measurer.measure(it, style, maxLines = 1).size.width <= slot }
            }
            if (fits) {
                LiquidSegmentedRow(tabs, selectedTabIndex, onTabSelected)
            } else {
                MiuixTabs(tabs, selectedTabIndex, onTabSelected, Modifier, PaddingValues())
            }
        }
        return
    }
    if (!isMaterial()) {
        MiuixTabs(tabs, selectedTabIndex, onTabSelected, modifier, contentPadding)
        return
    }
    BoxWithConstraints(modifier = modifier.fillMaxWidth()) {
        val style = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.Medium)
        val direction = LocalLayoutDirection.current
        val inner = maxWidth - contentPadding.calculateStartPadding(direction) - contentPadding.calculateEndPadding(direction)
        val slot = inner / tabs.size.coerceAtLeast(1) - SegmentPadding
        val fits = tabs.size <= SegmentedMaxTabs && remember(tabs, style, slot, density) {
            with(density) { tabs.all { measurer.measure(it, style, maxLines = 1).size.width.toDp() <= slot } }
        }
        MaterialTabs(tabs, selectedTabIndex, onTabSelected, contentPadding, fits)
    }
}

/** Largest tab count shown as a Liquid Glass segmented control. */
private const val LiquidSegmentMaxTabs = 5

/** Miuix tabs, scrolling when they do not fit. */
@Composable
private fun MiuixTabs(
    tabs: List<String>,
    selectedTabIndex: Int,
    onTabSelected: (Int) -> Unit,
    modifier: Modifier,
    contentPadding: PaddingValues,
) {
    val measurer = rememberTextMeasurer()
    val density = LocalDensity.current
    run {
        val style = TextStyle(fontSize = MiuixTabTextSize, fontWeight = FontWeight.Bold)
        val widest = remember(tabs, style, density) {
            with(density) { (tabs.maxOfOrNull { measurer.measure(it, style, maxLines = 1).size.width } ?: 0).toDp() }
        }
        val tabWidth = (widest + MiuixTabPadding).coerceAtLeast(TabRowDefaults.TabRowMinWidth)
        BoxWithConstraints(modifier = modifier.fillMaxWidth()) {
            val direction = LocalLayoutDirection.current
            val available = maxWidth - contentPadding.calculateStartPadding(direction) - contentPadding.calculateEndPadding(direction)
            val needed = tabWidth * tabs.size + MiuixTabGap * (tabs.size - 1).coerceAtLeast(0)
            if (needed <= available) {
                MiuixTabRow(
                    tabs = tabs,
                    selectedTabIndex = selectedTabIndex,
                    onTabSelected = onTabSelected,
                    modifier = Modifier.padding(contentPadding),
                    colors = TabRowDefaults.tabRowColors(backgroundColor = Color.Transparent),
                    minWidth = tabWidth,
                    maxWidth = tabWidth.coerceAtLeast(TabRowDefaults.TabRowMaxWidth),
                    itemSpacing = MiuixTabGap,
                )
            } else {
                MiuixScrollingTabs(tabs, selectedTabIndex, onTabSelected, tabWidth, contentPadding)
            }
        }
    }
}

/** Material segmented buttons when [fits], filter chips in a scrolling row otherwise. */
@Composable
private fun MaterialTabs(
    tabs: List<String>,
    selectedTabIndex: Int,
    onTabSelected: (Int) -> Unit,
    contentPadding: PaddingValues,
    fits: Boolean,
) {
    run {
        if (fits) {
            SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth().padding(contentPadding)) {
                tabs.forEachIndexed { index, label ->
                    SegmentedButton(
                        selected = index == selectedTabIndex,
                        onClick = { onTabSelected(index) },
                        shape = SegmentedButtonDefaults.itemShape(index = index, count = tabs.size),
                        label = { MaterialText(text = label, maxLines = 1) },
                    )
                }
            }
        } else {
            val listState = rememberLazyListState()
            LaunchedEffect(selectedTabIndex) {
                if (selectedTabIndex in tabs.indices) listState.animateScrollToItem(selectedTabIndex)
            }
            LazyRow(state = listState, contentPadding = contentPadding, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                itemsIndexed(tabs) { index, label ->
                    FilterChip(
                        selected = index == selectedTabIndex,
                        onClick = { onTabSelected(index) },
                        label = { MaterialText(text = label, maxLines = 1) },
                    )
                }
            }
        }
    }
}

/** Miuix tabs in a row that scrolls when they do not fit, keeping the selected tab in view. */
@Composable
private fun MiuixScrollingTabs(
    tabs: List<String>,
    selectedTabIndex: Int,
    onTabSelected: (Int) -> Unit,
    tabWidth: Dp,
    contentPadding: PaddingValues,
) {
    val listState = rememberLazyListState()
    LaunchedEffect(selectedTabIndex) {
        if (selectedTabIndex !in tabs.indices) return@LaunchedEffect
        val visible = listState.layoutInfo.visibleItemsInfo
        val item = visible.firstOrNull { it.index == selectedTabIndex }
        val viewport = listState.layoutInfo.viewportEndOffset
        if (item == null || item.offset < 0 || item.offset + item.size > viewport) {
            listState.animateScrollToItem((selectedTabIndex - 1).coerceAtLeast(0))
        }
    }
    val colors = ZeroTheme.colors
    val shape = RoundedCornerShape(TabRowDefaults.TabRowCornerRadius)
    LazyRow(
        state = listState,
        modifier = Modifier.fillMaxWidth().height(TabRowDefaults.TabRowHeight),
        contentPadding = contentPadding,
        horizontalArrangement = Arrangement.spacedBy(MiuixTabGap),
    ) {
        itemsIndexed(tabs) { index, label ->
            val selected = index == selectedTabIndex
            Box(
                modifier = Modifier
                    .fillMaxHeight()
                    .widthIn(min = tabWidth)
                    .clip(shape)
                    .then(if (selected) Modifier.background(colors.card) else Modifier.border(1.dp, colors.outline, shape))
                    .selectable(selected = selected, role = Role.Tab, onClick = { onTabSelected(index) })
                    .padding(horizontal = 12.dp),
                contentAlignment = Alignment.Center,
            ) {
                MiuixText(
                    text = label,
                    color = if (selected) colors.content else colors.contentMuted,
                    fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal,
                    fontSize = MiuixTabTextSize,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

/** Gap between Miuix tabs. */
private val MiuixTabGap = 9.dp

/** Text size of a Miuix tab label. */
private val MiuixTabTextSize = 16.sp

/** Horizontal padding inside a Miuix tab, on both sides together. */
private val MiuixTabPadding = 28.dp

/** Room a segmented button needs besides its label: padding and the check mark. */
private val SegmentPadding = 52.dp

/** Most tabs shown as one segmented row in the Material style. */
private const val SegmentedMaxTabs = 5

/** Small rounded label. */
@Composable
fun Badge(
    text: String,
    modifier: Modifier = Modifier,
    accent: Boolean = true,
    fontSize: TextUnit = 10.sp,
    fontWeight: FontWeight = FontWeight.Bold,
    cornerRadius: Dp = 6.dp,
    horizontalPadding: Dp = 6.dp,
    verticalPadding: Dp = 2.dp,
) {
    val foreground = if (accent) ZeroTheme.colors.accent else ZeroTheme.colors.contentMuted
    Text(
        text = text,
        modifier = modifier
            .background(
                color = foreground.copy(alpha = if (accent) 0.15f else 0.10f),
                shape = RoundedCornerShape(cornerRadius),
            )
            .padding(horizontal = horizontalPadding, vertical = verticalPadding),
        color = foreground,
        fontSize = fontSize,
        fontWeight = fontWeight,
        maxLines = 1,
    )
}

/** Accent message block; [danger] switches to the error color. */
@Composable
fun AccentBanner(
    text: String,
    modifier: Modifier = Modifier,
    compact: Boolean = false,
    textAlign: TextAlign? = null,
    danger: Boolean = false,
) {
    val tone = if (danger) ZeroTheme.colors.danger else ZeroTheme.colors.accent
    Box(
        modifier = modifier
            .background(
                color = tone.copy(alpha = 0.12f),
                shape = RoundedCornerShape(if (compact) 12.dp else 20.dp),
            )
            .padding(
                horizontal = if (compact) 10.dp else 16.dp,
                vertical = if (compact) 6.dp else 14.dp,
            ),
    ) {
        Text(
            text = text,
            modifier = Modifier.fillMaxWidth(),
            textAlign = textAlign,
            fontSize = if (compact) 12.sp else 13.sp,
            fontWeight = FontWeight.Medium,
            color = tone,
        )
    }
}
