package com.zeroui.kit.components

import top.yukonga.miuix.kmp.icon.MiuixIcons
import top.yukonga.miuix.kmp.icon.symbol.Album1
import top.yukonga.miuix.kmp.icon.symbol.Back
import top.yukonga.miuix.kmp.icon.symbol.Background
import top.yukonga.miuix.kmp.icon.symbol.Contacts
import top.yukonga.miuix.kmp.icon.symbol.File
import top.yukonga.miuix.kmp.icon.symbol.Filter
import top.yukonga.miuix.kmp.icon.symbol.Forward
import top.yukonga.miuix.kmp.icon.symbol.GridView
import top.yukonga.miuix.kmp.icon.symbol.Hide
import top.yukonga.miuix.kmp.icon.symbol.Image
import top.yukonga.miuix.kmp.icon.symbol.Import
import top.yukonga.miuix.kmp.icon.symbol.BackupData
import top.yukonga.miuix.kmp.icon.symbol.Widget
import top.yukonga.miuix.kmp.icon.symbol.Info
import top.yukonga.miuix.kmp.icon.symbol.Layers
import top.yukonga.miuix.kmp.icon.symbol.Link
import top.yukonga.miuix.kmp.icon.symbol.ListView
import top.yukonga.miuix.kmp.icon.symbol.MoreCircle
import top.yukonga.miuix.kmp.icon.symbol.Notes
import top.yukonga.miuix.kmp.icon.symbol.Pause
import top.yukonga.miuix.kmp.icon.symbol.Refresh
import top.yukonga.miuix.kmp.icon.symbol.Rename
import top.yukonga.miuix.kmp.icon.symbol.Reset
import top.yukonga.miuix.kmp.icon.symbol.Share
import top.yukonga.miuix.kmp.icon.symbol.Show
import top.yukonga.miuix.kmp.icon.symbol.Sidebar
import top.yukonga.miuix.kmp.icon.symbol.Sort1
import top.yukonga.miuix.kmp.icon.symbol.Stopwatch
import top.yukonga.miuix.kmp.icon.symbol.Theme
import top.yukonga.miuix.kmp.icon.symbol.Translate
import top.yukonga.miuix.kmp.icon.symbol.Tune
import top.yukonga.miuix.kmp.icon.symbol.Update
import top.yukonga.miuix.kmp.icon.symbol.VerticalSplit
import top.yukonga.miuix.kmp.icon.symbol.VolumeUp
import top.yukonga.miuix.kmp.icon.symbol.ZoomOut

object SettingIcons {

    val layers = SettingIcon({ MiuixIcons.Symbol.Layers.vector() }, { RoundedIcons.Layers }, IconHue.Indigo)

    val apps = SettingIcon({ MiuixIcons.Symbol.GridView.vector() }, { RoundedIcons.Apps }, IconHue.Indigo)

    /** QQ */

    val tune = SettingIcon({ MiuixIcons.Symbol.Tune.vector() }, { RoundedIcons.Tune }, IconHue.Blue)

    /** Trim */

    val share = SettingIcon({ MiuixIcons.Symbol.Share.vector() }, { RoundedIcons.Share }, IconHue.Blue)

    val reset = SettingIcon({ MiuixIcons.Symbol.Reset.vector() }, { RoundedIcons.RestartAlt }, IconHue.Orange)

    val importData = SettingIcon({ MiuixIcons.Symbol.Import.vector() }, { RoundedIcons.FileDownload }, IconHue.Teal)

    val backup = SettingIcon({ MiuixIcons.Symbol.BackupData.vector() }, { RoundedIcons.Layers }, IconHue.Indigo)

    val widget = SettingIcon({ MiuixIcons.Symbol.Widget.vector() }, { RoundedIcons.Widgets }, IconHue.Purple)

    val translate = SettingIcon({ MiuixIcons.Symbol.Translate.vector() }, { RoundedIcons.Translate }, IconHue.Blue)

    val theme = SettingIcon({ MiuixIcons.Symbol.Theme.vector() }, { RoundedIcons.Palette }, IconHue.Pink)

    val uiStyle = SettingIcon({ MiuixIcons.Symbol.VerticalSplit.vector() }, { RoundedIcons.DisplaySettings }, IconHue.Indigo)

    val monet = SettingIcon({ MiuixIcons.Symbol.Background.vector() }, { RoundedIcons.Wallpaper }, IconHue.Pink)

    val keyColor = SettingIcon({ MiuixIcons.Symbol.Theme.vector() }, { RoundedIcons.Colorize }, IconHue.Pink)

    val paletteStyle = SettingIcon({ MiuixIcons.Symbol.Album1.vector() }, { RoundedIcons.Style }, IconHue.Purple)

    val colorSpec = SettingIcon({ MiuixIcons.Symbol.Filter.vector() }, { RoundedIcons.Tune }, IconHue.Purple)

    val resetAppearance = SettingIcon({ MiuixIcons.Symbol.Reset.vector() }, { RoundedIcons.RestartAlt }, IconHue.Orange)

    val pureBlack = SettingIcon({ MiuixIcons.Symbol.Show.vector() }, { RoundedIcons.DarkMode }, IconHue.Gray)

    val reduceMotion = SettingIcon({ MiuixIcons.Symbol.Pause.vector() }, { RoundedIcons.Animation }, IconHue.Teal)

    val iconStyle = SettingIcon({ MiuixIcons.Symbol.Image.vector() }, { RoundedIcons.Interests }, IconHue.Purple)

    val material = SettingIcon({ MiuixIcons.Symbol.Layers.vector() }, { RoundedIcons.BlurOn }, IconHue.Teal)

    val predictiveBack = SettingIcon({ MiuixIcons.Symbol.Back.vector() }, { RoundedIcons.Swipe }, IconHue.Blue)

    val navTabs = SettingIcon({ MiuixIcons.Symbol.Sidebar.vector() }, { RoundedIcons.Tab }, IconHue.Indigo)

    val homeBackground = SettingIcon({ MiuixIcons.Symbol.Image.vector() }, { RoundedIcons.Image }, IconHue.Pink)

    val navLabels = SettingIcon({ MiuixIcons.Symbol.Rename.vector() }, { RoundedIcons.DriveFileRenameOutline }, IconHue.Blue)

    val uiScale = SettingIcon({ MiuixIcons.Symbol.ZoomOut.vector() }, { RoundedIcons.DisplaySettings }, IconHue.Indigo)

    val listDensity = SettingIcon({ MiuixIcons.Symbol.ListView.vector() }, { RoundedIcons.FormatListBulleted }, IconHue.Gray)

    val smoothCorners = SettingIcon({ MiuixIcons.Symbol.Album1.vector() }, { RoundedIcons.Widgets }, IconHue.Purple)

    val pageTransition = SettingIcon({ MiuixIcons.Symbol.Forward.vector() }, { RoundedIcons.Layers }, IconHue.Teal)

    val haptics = SettingIcon({ MiuixIcons.Symbol.VolumeUp.vector() }, { RoundedIcons.NotificationsActive }, IconHue.Orange)

    val topBar = SettingIcon({ MiuixIcons.Symbol.VerticalSplit.vector() }, { RoundedIcons.Layers }, IconHue.Indigo)

    val elasticScroll = SettingIcon({ MiuixIcons.Symbol.Sort1.vector() }, { RoundedIcons.Swipe }, IconHue.Teal)

    val homeTitle = SettingIcon({ MiuixIcons.Symbol.Rename.vector() }, { RoundedIcons.DriveFileRenameOutline }, IconHue.Blue)

    val wideNav = SettingIcon({ MiuixIcons.Symbol.Sidebar.vector() }, { RoundedIcons.Tab }, IconHue.Indigo)

    val dialogPosition = SettingIcon({ MiuixIcons.Symbol.MoreCircle.vector() }, { RoundedIcons.Widgets }, IconHue.Purple)

    val refreshRate = SettingIcon({ MiuixIcons.Symbol.Stopwatch.vector() }, { RoundedIcons.Speed }, IconHue.Green)

    val appLog = SettingIcon({ MiuixIcons.Symbol.Notes.vector() }, { RoundedIcons.BugReport }, IconHue.Red)

    val autoUpdate = SettingIcon({ MiuixIcons.Symbol.Update.vector() }, { RoundedIcons.SystemUpdate }, IconHue.Green)

    val hideLauncher = SettingIcon({ MiuixIcons.Symbol.Hide.vector() }, { RoundedIcons.VisibilityOff }, IconHue.Gray)

    val about = SettingIcon({ MiuixIcons.Symbol.Info.vector() }, { RoundedIcons.Info }, IconHue.Blue)

    val checkUpdate = SettingIcon({ MiuixIcons.Symbol.Refresh.vector() }, { RoundedIcons.Update }, IconHue.Green)

    val github = SettingIcon({ MiuixIcons.Symbol.Link.vector() }, { RoundedIcons.Code }, IconHue.Gray)

    val licenses = SettingIcon({ MiuixIcons.Symbol.File.vector() }, { RoundedIcons.Gavel }, IconHue.Gray)

    val contributors = SettingIcon({ MiuixIcons.Symbol.Contacts.vector() }, { RoundedIcons.Group }, IconHue.Indigo)

}
