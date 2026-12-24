package com.roflsockie.urvcards

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.roflsockie.urvcards.ui.UrvApp
import com.zeroui.kit.glass.OverlayHost
import com.zeroui.kit.theme.DarkMode
import com.zeroui.kit.theme.ThemeSettings
import com.zeroui.kit.theme.UiStyle
import com.zeroui.kit.theme.ZeroTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            ZeroTheme(
                ThemeSettings(style = UiStyle.Miuix, darkMode = DarkMode.Dark),
            ) {
                OverlayHost { UrvApp() }
            }
        }
    }
}
