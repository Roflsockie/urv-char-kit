package com.zeroui.kit.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.input.TextFieldDecorator
import androidx.compose.foundation.text.input.TextFieldLineLimits
import androidx.compose.foundation.text.input.TextFieldState
import androidx.compose.foundation.text.input.clearText
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.kyant.backdrop.shadow.Shadow
import com.kyant.shapes.Capsule
import com.zeroui.kit.R
import com.zeroui.kit.glass.LocalHeaderLayer
import com.zeroui.kit.glass.LocalLiquidIntensity
import com.zeroui.kit.glass.isLiquidEnabled
import com.zeroui.kit.glass.liquidGlassOver
import com.zeroui.kit.theme.ZeroTheme
import top.yukonga.miuix.kmp.icon.MiuixIcons
import top.yukonga.miuix.kmp.icon.symbol.Search
import top.yukonga.miuix.kmp.icon.symbol.SearchBoxClear

private val SearchHeight = 44.dp

/**
 * Single-line search box; [onSearch] gets the trimmed text when the keyboard's search key is pressed.
 * With Liquid Glass it is a glass capsule, refracting the page when placed under the top bar.
 */
@Composable
fun SearchField(
    state: TextFieldState,
    placeholder: String,
    onSearch: (String) -> Unit,
    modifier: Modifier = Modifier,
    focusRequester: FocusRequester? = null,
) {
    val keyboard = LocalSoftwareKeyboardController.current
    val submit = {
        keyboard?.hide()
        onSearch(state.text.toString().trim())
    }
    val colors = ZeroTheme.colors
    val focus = if (focusRequester != null) Modifier.focusRequester(focusRequester) else Modifier
    val clear: @Composable () -> Unit = {
        if (state.text.isNotEmpty()) {
            Box(
                modifier = Modifier
                    .size(32.dp)
                    .clip(CircleShape)
                    .clickable { state.clearText() },
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = MiuixIcons.Symbol.SearchBoxClear.vector(),
                    contentDescription = stringResource(R.string.clear),
                    tint = colors.contentMuted,
                    modifier = Modifier.size(18.dp),
                )
            }
        }
    }
    if (!isLiquidEnabled()) {
        TextField(
            state = state,
            label = placeholder,
            useLabelAsPlaceholder = true,
            lineLimits = TextFieldLineLimits.SingleLine,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            onKeyboardAction = { submit() },
            leadingIcon = {
                Icon(
                    imageVector = MiuixIcons.Symbol.Search.vector(),
                    contentDescription = null,
                    tint = colors.contentMuted,
                    modifier = Modifier.padding(start = 12.dp, end = 4.dp),
                )
            },
            trailingIcon = { Box(Modifier.padding(end = 8.dp)) { clear() } },
            modifier = modifier.fillMaxWidth().then(focus),
        )
        return
    }
    val header = LocalHeaderLayer.current
    val intensity = LocalLiquidIntensity.current
    val surface = if (header != null) {
        Modifier.liquidGlassOver(
            backdrop = header.layer,
            shape = { Capsule() },
            tint = colors.card.copy(alpha = 0.5f),
            blurRadius = 4.dp,
            refractionHeight = 12.dp,
            refractionAmount = 20.dp,
            intensity = intensity,
            shadow = Shadow(radius = 16.dp, alpha = 0.5f),
        )
    } else {
        Modifier.clip(Capsule()).background(colors.content.copy(alpha = 0.07f))
    }
    BasicTextField(
        state = state,
        modifier = modifier.fillMaxWidth().height(SearchHeight).then(surface).then(focus),
        textStyle = ZeroTheme.typography.body.copy(color = colors.content),
        cursorBrush = SolidColor(colors.accent),
        lineLimits = TextFieldLineLimits.SingleLine,
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        onKeyboardAction = { submit() },
        decorator = TextFieldDecorator { inner ->
            Row(
                modifier = Modifier.padding(start = 14.dp, end = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    imageVector = MiuixIcons.Symbol.Search.vector(),
                    contentDescription = null,
                    tint = colors.contentMuted,
                    modifier = Modifier.size(20.dp),
                )
                Box(Modifier.weight(1f).padding(horizontal = 8.dp), contentAlignment = Alignment.CenterStart) {
                    if (state.text.isEmpty()) {
                        Text(
                            text = placeholder,
                            style = ZeroTheme.typography.body,
                            color = colors.contentMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    inner()
                }
                clear()
            }
        },
    )
}
