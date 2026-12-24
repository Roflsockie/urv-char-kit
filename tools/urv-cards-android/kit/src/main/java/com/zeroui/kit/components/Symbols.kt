package com.zeroui.kit.components

import androidx.compose.ui.graphics.vector.ImageVector
import top.yukonga.miuix.kmp.symbol.VariableSymbol
import top.yukonga.miuix.kmp.symbol.toImageVector
import java.util.concurrent.ConcurrentHashMap

private val SymbolVectors = ConcurrentHashMap<String, ImageVector>()

/** Vector form of this symbol at its default weight, built once per symbol. */
internal fun VariableSymbol.vector(): ImageVector =
    SymbolVectors.getOrPut(name) { toImageVector() }
