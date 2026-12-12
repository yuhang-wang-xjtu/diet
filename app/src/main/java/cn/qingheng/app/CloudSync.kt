package cn.qingheng.app

import android.graphics.Color
import android.util.Base64
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/** Per-record sync: local edits are pushed, server/AI edits are pulled into the same records. */
class CloudSync(private val activity: ComponentActivity, private val store: Store, private val changed: () -> Unit) {
    companion object { const val ENDPOINT = "https://whalestuff.site/qingheng/api/v1" }
    private val prefs = activity.getSharedPreferences("food_cloud", android.content.Context.MODE_PRIVATE)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var job: Job? = null
    private var message: String? = null
    private var statusView: TextView? = null
    private val connected get() = !prefs.getString("token", null).isNullOrBlank()
    init { activity.lifecycle.addObserver(LifecycleEventObserver { _, event -> if (event == Lifecycle.Event.ON_DESTROY) { scope.cancel(); statusView = null } }) }
    fun status(): String = message ?: if (!connected) "尚未连接饮食服务器" else prefs.getString("last_sync", "已连接，等待同步")!!
    fun close() { scope.cancel(); statusView = null }
    private fun setStatus(text: String) { message = text; statusView?.text = text }
    private fun request(path: String, body: JSONObject? = null, token: String? = prefs.getString("token", null), binary: Boolean = false): ByteArray {
        val connection = URL(ENDPOINT + path).openConnection() as HttpURLConnection
        connection.connectTimeout = 15000; connection.readTimeout = 90000; connection.instanceFollowRedirects = false
        connection.setRequestProperty("Accept", if (binary) "image/*" else "application/json")
        token?.let { connection.setRequestProperty("Authorization", "Bearer $it") }
        try {
            if (body != null) {
                connection.requestMethod = "POST"; connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = connection.responseCode
            val bytes = (if (code in 200..299) connection.inputStream else connection.errorStream)?.use { it.readBytes() } ?: byteArrayOf()
            if (code !in 200..299) error(runCatching { JSONObject(String(bytes, Charsets.UTF_8)).getString("error") }.getOrDefault("服务器返回 $code"))
            return bytes
        } finally { connection.disconnect() }
    }
    fun sync(manual: Boolean = false) {
        if (!connected) { if (manual) configure(); return }
        if (job?.isActive == true) return
        job = scope.launch {
            setStatus("正在同步饮食和照片…")
            try {
                withContext(Dispatchers.IO) { while (synchronize()) ensureActive() }
                val text = "同步完成 · ${java.time.LocalDateTime.now().format(java.time.format.DateTimeFormatter.ofPattern("MM-dd HH:mm"))}"
                prefs.edit().putString("last_sync", text).apply(); setStatus(text)
                changed()
                if (manual) Toast.makeText(activity, "饮食与照片已同步，服务器修改已读取", Toast.LENGTH_SHORT).show()
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                setStatus("同步失败，记录仍保存在本机：${e.message}")
                if (manual) Toast.makeText(activity, status(), Toast.LENGTH_LONG).show()
            }
        }
    }
    private fun synchronize(): Boolean {
        val batch = store.cloudRows(true).take(100)
        val pending = if (batch.any { it.entry.photo.isNotBlank() }) batch.take(8) else batch
        val deletes = store.cloudDeletions().toSet()
        val photoHashes = mutableMapOf<String, String>()
        val changes = JSONArray()
        pending.forEach { row ->
            val change = JSONObject().put("id", row.cloudId)
            val photo = FoodPhotos.exportBytes(activity, row.entry.photo)
            val hash = photo?.let { bytes -> MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) } + ".jpg" }.orEmpty()
            photoHashes[row.cloudId] = hash
            change.put("entry", CloudJson.encode(row.entry, hash))
            if (photo != null) change.put("photo_base64", Base64.encodeToString(photo, Base64.NO_WRAP))
            changes.put(change)
        }
        deletes.forEach { changes.put(JSONObject().put("id", it).put("deleted", true)) }
        val response = JSONObject(String(request("/sync", JSONObject().put("cursor", prefs.getLong("cursor", 0)).put("changes", changes)), Charsets.UTF_8))
        job?.ensureActive()
        val existing = store.cloudRows().associateBy { it.cloudId }
        val sent = pending.associateBy { it.cloudId }
        val received = response.getJSONArray("changes")
        for (index in 0 until received.length()) {
            val remote = received.getJSONObject(index)
            val id = remote.getString("id")
            var entry: Entry? = null
            if (!remote.getBoolean("deleted")) {
                val hash = remote.optString("photo", "")
                val local = existing[id]
                val photo = when {
                    hash.isBlank() -> ""
                    sent[id] != null && photoHashes[id] == hash -> sent.getValue(id).entry.photo
                    local != null && local.remotePhoto == hash && FoodPhotos.exportBytes(activity, local.entry.photo) != null -> local.entry.photo
                    else -> FoodPhotos.restoreBytes(activity, request("/photos/$hash", binary = true))
                }
                entry = CloudJson.decode(remote, photo)
            }
            store.applyCloud(remote, entry, sent[id]?.generation, id in deletes)
        }
        prefs.edit().putLong("cursor", response.getLong("cursor")).commit()
        return store.cloudRows(true).isNotEmpty() || store.cloudDeletions().isNotEmpty()
    }
    fun configure() {
        val sheet = DesignSheet(activity, "饮食云同步", "whalestuff.site", "连接并同步饮食")
        val c = sheet.content
        c.addView(DesignUi.text(activity, "连接后上传已有及新增的饮食、营养、餐次和本次食物照片，并读取服务器或AI的修改。运动、体重和步数不上传。", 14f, DesignUi.muted))
        DesignUi.space(c, 16)
        val code = EditText(activity).apply {
            hint = "输入一次性连接码"; setSingleLine(true)
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD or android.text.InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS or android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            c.addView(this)
        }
        c.addView(DesignUi.text(activity, status(), 13f, DesignUi.muted))
        sheet.saveButton!!.setOnClickListener {
            if (code.text.isBlank()) { code.error = "请输入连接码"; return@setOnClickListener }
            sheet.saveButton.isEnabled = false
            scope.launch {
                try {
                    val result = withContext(Dispatchers.IO) { JSONObject(String(request("/pair", JSONObject().put("code", code.text.toString().trim()), token = null), Charsets.UTF_8)) }
                    prefs.edit().putString("token", result.getString("token")).putLong("cursor", 0).apply()
                    message = null; sheet.dismiss(); sync(true)
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) { code.error = e.message; sheet.saveButton.isEnabled = true }
            }
        }
        if (connected) c.addView(DesignUi.button(activity, "断开同步", false) {
            job?.cancel(); prefs.edit().remove("token").apply(); message = null; sheet.dismiss(); changed()
        })
        sheet.show(); FormKeyboard(c) { sheet.saveButton.performClick() }
    }
    fun settings(parent: LinearLayout) {
        val card = DesignUi.surface(activity)
        parent.addView(card); DesignUi.space(parent, 14)
        card.addView(DesignUi.text(activity, "饮食云同步", 19f, bold = true))
        card.addView(DesignUi.text(activity, "whalestuff.site · 饮食和本次照片", 13f, DesignUi.muted))
        statusView = DesignUi.text(activity, status(), 13f, DesignUi.green).also { card.addView(it) }
        card.addView(DesignUi.button(activity, if (connected) "立即上传 / 读取服务器修改" else "连接饮食服务器", false) { sync(true) })
        if (connected) card.addView(DesignUi.button(activity, "重新连接 / 断开", false) { configure() })
    }
}
