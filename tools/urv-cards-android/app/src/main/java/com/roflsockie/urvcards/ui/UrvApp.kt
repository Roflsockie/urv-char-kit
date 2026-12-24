package com.roflsockie.urvcards.ui

import android.content.Context
import android.content.Intent
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.roflsockie.urvcards.BuildConfig
import com.roflsockie.urvcards.logic.*
import com.zeroui.kit.components.Button
import com.zeroui.kit.components.ButtonVariant
import com.zeroui.kit.components.Card
import com.zeroui.kit.components.Text
import com.zeroui.kit.components.TextButton
import com.zeroui.kit.components.TextField
import com.zeroui.kit.theme.ZeroTheme
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private enum class Tab(val label: String) { Catalog("Каталог"), Import("Импорт с Chub"), Settings("Настройки") }
private enum class Filter(val label: String) { All("Все"), Forks("Форки"), Sources("Исходники") }

private fun pluralRu(n: Int, one: String, few: String, many: String): String {
    val n10 = n % 10; val n100 = n % 100
    val word = when {
        n10 == 1 && n100 != 11 -> one
        n10 in 2..4 && n100 !in 12..14 -> few
        else -> many
    }
    return "$n $word"
}

internal object KeyStore {
    private const val PREFS = "urv_cards_settings"
    private const val KEY = "deepl_key"
    // Ключ DeepL по умолчанию приходит из local.properties сборки (BuildConfig),
    // в Git не хранится. Пуст — пользователь вводит свой в Настройках. В UI не отображается.
    internal val DEFAULT_DEEPL_KEY: String = BuildConfig.DEFAULT_DEEPL_KEY
    fun load(ctx: Context): String {
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return if (prefs.contains(KEY)) prefs.getString(KEY, "").orEmpty() else DEFAULT_DEEPL_KEY
    }
    fun save(ctx: Context, key: String) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, key.trim()).apply()
    }
}

/** AlertDialog в тёмной Material-схеме поверх Miuix-карточки (иначе диалог белый). */
@Composable
private fun DarkAlertDialog(
    onDismissRequest: () -> Unit,
    title: (@Composable () -> Unit)? = null,
    text: (@Composable () -> Unit)? = null,
    confirmButton: @Composable () -> Unit,
    dismissButton: (@Composable () -> Unit)? = null,
) {
    val colors = ZeroTheme.colors
    androidx.compose.material3.MaterialTheme(
        colorScheme = androidx.compose.material3.darkColorScheme(
            primary = colors.accent, onPrimary = colors.onAccent,
            surface = colors.card, onSurface = colors.content,
            surfaceVariant = colors.card, onSurfaceVariant = colors.contentMuted,
            background = colors.page, onBackground = colors.content,
            error = colors.danger, onError = colors.onDanger,
        ),
    ) {
        AlertDialog(
            onDismissRequest = onDismissRequest,
            containerColor = colors.card,
            titleContentColor = colors.content,
            textContentColor = colors.content,
            title = title, text = text,
            confirmButton = confirmButton, dismissButton = dismissButton,
        )
    }
}

private object CoverCache {
    val map = mutableMapOf<String, android.graphics.Bitmap?>()
}

@Composable
private fun Cover(storage: CardsStorage, url: String, title: String, modifier: Modifier = Modifier) {
    var bmp by remember(url) { mutableStateOf<android.graphics.Bitmap?>(CoverCache.map[url]) }
    LaunchedEffect(url) {
        if (url.startsWith("http") && bmp == null) {
            bmp = withContext(Dispatchers.IO) { CoverStore.loadBitmap(storage, url) }
            bmp?.let { CoverCache.map[url] = it }
        }
    }
    val colors = ZeroTheme.colors
    Box(modifier.background(colors.card), contentAlignment = Alignment.Center) {
        val b = bmp
        if (b != null) {
            Image(b.asImageBitmap(), contentDescription = null, modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        } else {
            val ch = title.trim().firstOrNull()?.toString() ?: "?"
            Text(ch.uppercase(), color = colors.accent, fontSize = 28.sp, fontWeight = FontWeight.Bold)
        }
    }
}

private fun openJsonFile(ctx: Context, storage: CardsStorage, relDir: String, fileName: String): String? {
    val uri = storage.uriFor(relDir, fileName) ?: return "Файл не найден: $fileName"
    return try {
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/json")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        ctx.startActivity(intent); null
    } catch (e: Exception) { "Не удалось открыть файл: ${e.message}" }
}

@Composable
fun UrvApp() {
    val context = LocalContext.current
    val storage = remember { CardsStorage(context.applicationContext) }
    val scope = rememberCoroutineScope()
    val colors = ZeroTheme.colors

    var tab by remember { mutableStateOf(Tab.Catalog) }
    var filter by remember { mutableStateOf(Filter.All) }
    var search by remember { mutableStateOf("") }
    var catalog by remember { mutableStateOf<List<CatalogItem>>(emptyList()) }
    var sources by remember { mutableStateOf<List<SourceItem>>(emptyList()) }

    var importLink by remember { mutableStateOf("") }
    var importBusy by remember { mutableStateOf(false) }
    var importError by remember { mutableStateOf<String?>(null) }
    var preview by remember { mutableStateOf<Imported?>(null) }

    var forkBusyFile by remember { mutableStateOf<String?>(null) }
    var deeplKey by remember { mutableStateOf("") }
    var settingsMsg by remember { mutableStateOf<String?>(null) }
    var checkMsg by remember { mutableStateOf<String?>(null) }
    var checkBusy by remember { mutableStateOf(false) }

    var status by remember { mutableStateOf<String?>(null) }
    var statusSettings by remember { mutableStateOf(false) }
    var selectedFork by remember { mutableStateOf<CatalogItem?>(null) }
    var selectedSource by remember { mutableStateOf<SourceItem?>(null) }
    var forkCheck by remember { mutableStateOf<List<String>>(emptyList()) }
    var pendingDelete by remember { mutableStateOf<Pair<String, String>?>(null) } // relDir to fileName

    fun reload() {
        scope.launch {
            val (cat, src) = withContext(Dispatchers.IO) {
                try { storage.ensureCardsDirs() } catch (_: Exception) {}
                loadCatalog(storage) to loadSources(storage)
            }
            catalog = cat; sources = src
        }
    }

    fun showStatus(msg: String, toSettings: Boolean = false) { status = msg; statusSettings = toSettings }

    fun startFork(sourceFile: String) {
        if (forkBusyFile != null) return
        forkBusyFile = sourceFile
        val key = deeplKey
        scope.launch {
            val result = runCatching {
                withContext(Dispatchers.IO) { runFork(storage, sourceFile, key) }
            }
            forkBusyFile = null
            result.onSuccess { r ->
                showStatus("Форк готов: ${r.written}\nЗнаков DeepL: ${r.chars}" + if (r.check.isEmpty()) "\nПроверка: OK" else "\nПроверка: ${r.check.joinToString("; ")}")
                filter = Filter.Forks; tab = Tab.Catalog
                reload()
            }.onFailure { e ->
                val msg = e.message ?: "Ошибка форка"
                showStatus(msg, toSettings = msg.contains("ключ", ignoreCase = true) || msg.contains("DeepL", ignoreCase = true))
            }
        }
    }

    LaunchedEffect(Unit) {
        deeplKey = KeyStore.load(context)
        reload()
    }

    // Загрузка деталей при открытии форка
    LaunchedEffect(selectedFork?.file) {
        val f = selectedFork ?: return@LaunchedEffect
        forkCheck = withContext(Dispatchers.IO) { checkCardFile(storage, CardsStorage.REL_FORKS, f.file) }
    }

    Column(Modifier.fillMaxSize().background(colors.page).statusBarsPadding().navigationBarsPadding()) {
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when (tab) {
                Tab.Catalog -> CatalogScreen(
                    storage = storage,
                    search = search, onSearch = { search = it },
                    filter = filter, onFilter = { filter = it },
                    catalog = catalog, sources = sources,
                    forkBusyFile = forkBusyFile,
                    onFork = { startFork(it) },
                    onOpenFork = { selectedFork = it },
                    onOpenSource = { selectedSource = it },
                    onGoImport = { tab = Tab.Import },
                )
                Tab.Import -> ImportScreen(
                    storage = storage,
                    link = importLink, onLink = { importLink = it },
                    busy = importBusy, error = importError, preview = preview,
                    previewAvatar = preview?.avatarUrl?.takeIf { it.isNotBlank() }
                        ?: sources.firstOrNull { it.file == preview?.fileName }?.avatarUrl.orEmpty(),
                    forkBusy = forkBusyFile != null,
                    onImport = {
                        importBusy = true; importError = null
                        scope.launch {
                            val r = runCatching { withContext(Dispatchers.IO) { importChub(storage, importLink) } }
                            importBusy = false
                            r.onSuccess { imp ->
                                preview = imp; reload()
                            }.onFailure { e -> importError = e.message ?: "Ошибка импорта" }
                        }
                    },
                    onClear = { importLink = ""; importError = null; preview = null },
                    onForkPreview = { f -> startFork(f) },
                    onOpenPreview = { f ->
                        openJsonFile(context, storage, CardsStorage.REL_SOURCES, f)?.let { showStatus(it) }
                    },
                    onShowInCatalog = { filter = Filter.Sources; tab = Tab.Catalog },
                )
                Tab.Settings -> SettingsScreen(
                    key = deeplKey, onKey = { deeplKey = it; checkMsg = null },
                    msg = settingsMsg, checkMsg = checkMsg, checkBusy = checkBusy,
                    onSave = {
                        KeyStore.save(context, deeplKey); deeplKey = KeyStore.load(context)
                        settingsMsg = "Ключ DeepL сохранён"
                        showStatus("Ключ DeepL сохранён")
                    },
                    onCheck = {
                        checkBusy = true; checkMsg = null
                        val k = deeplKey
                        scope.launch {
                            val r = runCatching { withContext(Dispatchers.IO) { deeplCheckKey(k) } }
                            checkBusy = false
                            checkMsg = r.getOrElse { "Ошибка DeepL: ${it.message}" }
                        }
                    },
                    onReload = { reload(); showStatus("Каталог обновлён") },
                )
            }
        }
        // Нижняя навигация
        Row(Modifier.fillMaxWidth().background(colors.card).padding(vertical = 6.dp)) {
            Tab.entries.forEach { t ->
                val selected = tab == t
                Column(
                    Modifier.weight(1f).clickable { tab = t }.padding(vertical = 6.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(t.label, color = if (selected) colors.accent else colors.contentMuted, fontSize = 13.sp, fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal)
                }
            }
        }
    }

    status?.let { msg ->
        DarkAlertDialog(
            onDismissRequest = { status = null },
            title = { Text("URV Cards") },
            text = { Text(msg) },
            confirmButton = { TextButton("OK", onClick = { status = null }) },
            dismissButton = if (statusSettings) {
                { TextButton("Настройки", onClick = { status = null; tab = Tab.Settings }) }
            } else null,
        )
    }

    selectedFork?.let { item ->
        val relPath = "Download/cards/forks/${item.file}"
        DarkAlertDialog(
            onDismissRequest = { selectedFork = null },
            title = { Text(item.title) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text("Форк · RU", color = colors.contentMuted, fontSize = 13.sp)
                    Spacer(Modifier.height(8.dp))
                    if (item.labels.isNotEmpty()) Text(item.labels.joinToString(" · "))
                    if (item.tags.isNotEmpty()) Text("Теги: ${item.tags.joinToString(", ")}")
                    if (item.source.isNotEmpty()) Text("Источник: ${item.source}")
                    Text(relPath, color = colors.contentMuted, fontSize = 12.sp)
                    Spacer(Modifier.height(8.dp))
                    Text(if (forkCheck.isEmpty()) "Проверка: OK" else "Проверка:\n${forkCheck.joinToString("\n• ", prefix = "• ")}")
                }
            },
            confirmButton = {
                TextButton("Открыть файл", onClick = {
                    openJsonFile(context, storage, CardsStorage.REL_FORKS, item.file)?.let { showStatus(it) }
                })
            },
            dismissButton = {
                Row {
                    TextButton("Удалить", onClick = { pendingDelete = CardsStorage.REL_FORKS to item.file; selectedFork = null })
                    TextButton("Закрыть", onClick = { selectedFork = null })
                }
            },
        )
    }

    selectedSource?.let { item ->
        val relPath = "Download/cards/sources/${item.file}"
        DarkAlertDialog(
            onDismissRequest = { selectedSource = null },
            title = { Text(item.name) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text("Исходник · EN", color = colors.contentMuted, fontSize = 13.sp)
                    Spacer(Modifier.height(8.dp))
                    if (item.tags.isNotEmpty()) Text("Теги: ${item.tags.joinToString(", ")}")
                    if (item.source.isNotEmpty()) Text("Источник: ${item.source}")
                    Text(relPath, color = colors.contentMuted, fontSize = 12.sp)
                }
            },
            confirmButton = {
                TextButton("Форк", onClick = { selectedSource = null; startFork(item.file) })
            },
            dismissButton = {
                Row {
                    TextButton("Открыть файл", onClick = {
                        openJsonFile(context, storage, CardsStorage.REL_SOURCES, item.file)?.let { showStatus(it) }
                    })
                    TextButton("Удалить", onClick = { pendingDelete = CardsStorage.REL_SOURCES to item.file; selectedSource = null })
                    TextButton("Закрыть", onClick = { selectedSource = null })
                }
            },
        )
    }

    pendingDelete?.let { (relDir, fileName) ->
        DarkAlertDialog(
            onDismissRequest = { pendingDelete = null },
            title = { Text("Удалить файл?") },
            text = { Text(fileName) },
            confirmButton = {
                TextButton("Удалить", onClick = {
                    pendingDelete = null
                    scope.launch {
                        val r = runCatching {
                            withContext(Dispatchers.IO) {
                                if (relDir == CardsStorage.REL_FORKS) deleteFork(storage, fileName) else deleteSource(storage, fileName)
                            }
                        }
                        r.onSuccess { reload() }.onFailure { showStatus(it.message ?: "Ошибка удаления") }
                    }
                })
            },
            dismissButton = { TextButton("Отмена", onClick = { pendingDelete = null }) },
        )
    }
}

@Composable
private fun CatalogScreen(
    storage: CardsStorage,
    search: String, onSearch: (String) -> Unit,
    filter: Filter, onFilter: (Filter) -> Unit,
    catalog: List<CatalogItem>, sources: List<SourceItem>,
    forkBusyFile: String?,
    onFork: (String) -> Unit,
    onOpenFork: (CatalogItem) -> Unit,
    onOpenSource: (SourceItem) -> Unit,
    onGoImport: () -> Unit,
) {
    val q = search.trim().lowercase()
    val forks = if (filter != Filter.Sources) catalog.filter { q.isEmpty() || it.name.lowercase().contains(q) || it.file.lowercase().contains(q) } else emptyList()
    val srcs = if (filter != Filter.Forks) sources.filter { q.isEmpty() || it.name.lowercase().contains(q) || it.file.lowercase().contains(q) } else emptyList()
    val colors = ZeroTheme.colors

    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        Spacer(Modifier.height(12.dp))
        Text("URV Cards", fontSize = 26.sp, fontWeight = FontWeight.Bold)
        Text("Каталог", color = colors.contentMuted, fontSize = 14.sp)
        Spacer(Modifier.height(10.dp))
        @Suppress("DEPRECATION")
        TextField(value = search, onValueChange = onSearch, modifier = Modifier.fillMaxWidth(),
            label = "Поиск по каталогу", useLabelAsPlaceholder = true, singleLine = true)
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Filter.entries.forEach { f ->
                TextButton(f.label, onClick = { onFilter(f) },
                    variant = if (filter == f) ButtonVariant.Primary else ButtonVariant.Secondary)
            }
        }
        Spacer(Modifier.height(8.dp))

        val emptyAll = catalog.isEmpty() && sources.isEmpty()
        if (emptyAll && q.isEmpty()) {
            Column(Modifier.fillMaxWidth().padding(top = 64.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Text("В каталоге пока пусто", fontSize = 20.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(6.dp))
                Text("Импортируйте карточку с Chub: она сохранится в исходники, а форк появится здесь.",
                    color = colors.contentMuted, fontSize = 14.sp)
                Spacer(Modifier.height(16.dp))
                TextButton("Импорт с Chub", onClick = onGoImport, variant = ButtonVariant.Primary)
            }
            return@Column
        }

        LazyVerticalGrid(
            columns = GridCells.Fixed(2),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
            contentPadding = PaddingValues(bottom = 24.dp),
            modifier = Modifier.fillMaxSize(),
        ) {
            if (forks.isEmpty() && srcs.isEmpty()) {
                item(span = { GridItemSpan(2) }) {
                    Column(Modifier.fillMaxWidth().padding(top = 64.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Text("Ничего не найдено", fontSize = 18.sp, fontWeight = FontWeight.Bold)
                        Text("По запросу «${search.trim()}» карточек нет.", color = colors.contentMuted, fontSize = 13.sp)
                    }
                }
            }
            if (forks.isNotEmpty()) {
                item(span = { GridItemSpan(2) }) {
                    Column {
                        Text("Форки", fontSize = 22.sp, fontWeight = FontWeight.Bold)
                        Text("${pluralRu(forks.size, "карточка", "карточки", "карточек")} · переведены DeepL", color = colors.contentMuted, fontSize = 13.sp)
                    }
                }
                items(forks, key = { "fork-${it.file}" }) { item ->
                    CatalogCard(storage = storage, title = item.name, avatar = item.avatarUrl, isFork = true,
                        caption = "Форк · RU", busy = false, actionText = "Открыть",
                        onClick = { onOpenFork(item) }, onAction = { onOpenFork(item) })
                }
            }
            if (srcs.isNotEmpty()) {
                item(span = { GridItemSpan(2) }) {
                    Column {
                        Text("Исходники", fontSize = 22.sp, fontWeight = FontWeight.Bold)
                        Text("${pluralRu(srcs.size, "исходник", "исходника", "исходников")} · Chub", color = colors.contentMuted, fontSize = 13.sp)
                    }
                }
                items(srcs, key = { "src-${it.file}" }) { item ->
                    val busy = forkBusyFile == item.file
                    CatalogCard(storage = storage, title = item.name, avatar = item.avatarUrl, isFork = false,
                        caption = if (busy) "Перевод через DeepL…" else "Исходник · EN", busy = busy,
                        actionText = if (busy) "…" else "Форк",
                        onClick = { if (!busy) onFork(item.file) },
                        onAction = { if (!busy) onFork(item.file) },
                        onLongTitle = { onOpenSource(item) })
                }
            }
        }
    }
}

@Composable
private fun CatalogCard(
    storage: CardsStorage,
    title: String, avatar: String, isFork: Boolean, caption: String, busy: Boolean,
    actionText: String, onClick: () -> Unit, onAction: () -> Unit, onLongTitle: (() -> Unit)? = null,
) {
    val colors = ZeroTheme.colors
    Column(Modifier.fillMaxWidth()) {
        Box(Modifier.fillMaxWidth().aspectRatio(1f).clip(RoundedCornerShape(16.dp)).clickable(enabled = !busy) { onClick() }) {
            Cover(storage, avatar, title, Modifier.fillMaxSize())
            Box(
                Modifier.padding(8.dp).align(Alignment.TopStart)
                    .clip(RoundedCornerShape(6.dp))
                    .background(if (isFork) colors.accent else Color.White.copy(alpha = 0.85f))
                    .padding(horizontal = 7.dp, vertical = 3.dp),
            ) {
                Text(if (isFork) "RU" else "EN", color = if (isFork) colors.onAccent else Color.Black, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
            if (busy) {
                Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.35f)))
                CircularProgressIndicator(Modifier.align(Alignment.Center).size(32.dp), color = colors.accent)
            }
        }
        Spacer(Modifier.height(6.dp))
        Text(title, maxLines = 2, overflow = TextOverflow.Ellipsis, fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
            modifier = if (onLongTitle != null) Modifier.clickable { onLongTitle() } else Modifier)
        Text(caption, color = colors.contentMuted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Spacer(Modifier.height(4.dp))
        TextButton(actionText, onClick = onAction, enabled = !busy, variant = ButtonVariant.Primary, modifier = Modifier.fillMaxWidth())
    }
}

@Composable
private fun ImportScreen(
    storage: CardsStorage,
    link: String, onLink: (String) -> Unit, busy: Boolean, error: String?, preview: Imported?, previewAvatar: String,
    forkBusy: Boolean, onImport: () -> Unit, onClear: () -> Unit,
    onForkPreview: (String) -> Unit, onOpenPreview: (String) -> Unit, onShowInCatalog: () -> Unit,
) {
    val colors = ZeroTheme.colors
    val clipboard = LocalClipboardManager.current
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp)) {
        Text("Импорт с Chub", fontSize = 28.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        Text("Вставьте ссылку на карточку с chub.ai. Карточка сохранится в папку исходников, а форк можно сделать сразу.",
            color = colors.contentMuted, fontSize = 14.sp)
        Spacer(Modifier.height(16.dp))
        @Suppress("DEPRECATION")
        TextField(value = link, onValueChange = onLink, modifier = Modifier.fillMaxWidth(),
            label = "https://chub.ai/characters/…", useLabelAsPlaceholder = true, singleLine = true, enabled = !busy)
        if (error != null) {
            Spacer(Modifier.height(8.dp))
            val msg = if (error.lowercase().startsWith("ошибка")) error else "Ошибка: $error"
            Text(msg, color = colors.danger, fontSize = 13.sp)
        }
        Spacer(Modifier.height(14.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            TextButton("Импортировать", onClick = onImport, enabled = !busy && link.isNotBlank(), variant = ButtonVariant.Primary)
            TextButton("Очистить", onClick = onClear, enabled = !busy && (link.isNotEmpty() || error != null || preview != null))
            TextButton("Вставить", onClick = {
                clipboard.getText()?.text?.let { onLink(it) }
            }, enabled = !busy)
        }
        if (busy) {
            Spacer(Modifier.height(14.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(18.dp), color = colors.contentMuted)
                Spacer(Modifier.width(10.dp))
                Text("Скачиваю карточку с Chub…", color = colors.contentMuted, fontSize = 14.sp)
            }
        }
        if (preview != null) {
            Spacer(Modifier.height(20.dp))
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Cover(storage, previewAvatar, preview.title, Modifier.size(72.dp).clip(RoundedCornerShape(10.dp)))
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(preview.title, fontSize = 16.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text("Сохранено в источники", color = colors.contentMuted, fontSize = 13.sp)
                            Text("Download/cards/sources/${preview.fileName}", color = colors.contentMuted, fontSize = 11.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        }
                    }
                    Spacer(Modifier.height(12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        TextButton("Форк", onClick = { onForkPreview(preview.fileName) }, enabled = !forkBusy, variant = ButtonVariant.Primary)
                        TextButton("Открыть файл", onClick = { onOpenPreview(preview.fileName) })
                    }
                }
            }
            Spacer(Modifier.height(10.dp))
            TextButton("Показать в каталоге", onClick = onShowInCatalog)
        }
    }
}

@Composable
private fun SettingsScreen(
    key: String, onKey: (String) -> Unit, msg: String?, checkMsg: String?, checkBusy: Boolean,
    onSave: () -> Unit, onCheck: () -> Unit, onReload: () -> Unit,
) {
    val colors = ZeroTheme.colors
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp)) {
        Text("Настройки", fontSize = 28.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(16.dp))
        Text("DeepL", fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(8.dp))
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp)) {
                Text("Ключ DeepL", fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.height(8.dp))
                @Suppress("DEPRECATION")
                TextField(value = key, onValueChange = onKey, modifier = Modifier.fillMaxWidth(),
                    label = "Вставьте ключ DeepL", useLabelAsPlaceholder = true, singleLine = true,
                    visualTransformation = PasswordVisualTransformation())
                Spacer(Modifier.height(6.dp))
                Text("Ключ хранится на этом устройстве (SharedPreferences) и отправляется только в DeepL.",
                    color = colors.contentMuted, fontSize = 12.sp)
                if (msg != null) { Spacer(Modifier.height(6.dp)); Text(msg, color = colors.success, fontSize = 13.sp) }
                Spacer(Modifier.height(10.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TextButton("Сохранить", onClick = onSave, variant = ButtonVariant.Primary)
                    TextButton("Проверить ключ", onClick = onCheck, enabled = !checkBusy && key.isNotBlank())
                }
                if (checkBusy) {
                    Spacer(Modifier.height(10.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        CircularProgressIndicator(Modifier.size(16.dp))
                        Spacer(Modifier.width(8.dp)); Text("Проверяю ключ…", color = colors.contentMuted, fontSize = 13.sp)
                    }
                }
                if (checkMsg != null) {
                    Spacer(Modifier.height(8.dp))
                    val isErr = checkMsg.startsWith("Ошибка")
                    Text(checkMsg, color = if (isErr) colors.danger else colors.success, fontSize = 13.sp)
                }
            }
        }
        Spacer(Modifier.height(20.dp))
        Text("Папка карточек", fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(8.dp))
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp)) {
                Text(CardsStorage.ROOT_PATH, fontSize = 13.sp)
                Spacer(Modifier.height(4.dp))
                Text("sources/ — исходники с Chub, forks/ — переведённые форки и forks.json",
                    color = colors.contentMuted, fontSize = 12.sp)
                Spacer(Modifier.height(10.dp))
                Button(onClick = onReload) { Text("Обновить каталог") }
            }
        }
        Spacer(Modifier.height(16.dp))
        Text("Форк делается из исходника в каталоге: кнопка «Форк» на карточке EN. Без ключа DeepL форк останавливается и ничего не записывает.",
            color = colors.contentMuted, fontSize = 13.sp)
    }
}
