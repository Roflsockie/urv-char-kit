package com.zeroui.kit.theme

import org.junit.Assert.assertEquals
import org.junit.Test

class ColorSpecModeTest {
    @Test
    fun cmfAlwaysResolvesTo2026() {
        for (mode in ColorSpecMode.entries) {
            assertEquals(2026, mode.resolve(PaletteStyle.Cmf))
        }
    }

    @Test
    fun stylesWithoutA2025VariantResolveTo2021() {
        val single = PaletteStyle.entries.filter { it != PaletteStyle.Cmf && !it.supportsSpec2025 }
        for (style in single) {
            for (mode in ColorSpecMode.entries) {
                assertEquals(2021, mode.resolve(style))
            }
        }
    }

    @Test
    fun explicitModesApplyToStylesWithA2025Variant() {
        for (style in PaletteStyle.entries.filter { it.supportsSpec2025 }) {
            assertEquals(2021, ColorSpecMode.Spec2021.resolve(style))
            assertEquals(2025, ColorSpecMode.Spec2025.resolve(style))
        }
    }

    @Test
    fun cmfSchemeBuildsForBothDarkStates() {
        colorSchemeFromSeed(MaterialBaselineSeed, PaletteStyle.Cmf, dark = false)
        colorSchemeFromSeed(MaterialBaselineSeed, PaletteStyle.Cmf, dark = true)
    }
}
