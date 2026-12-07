package app.nazzel

import android.content.ContentValues
import android.content.Context
import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.MediaStore
import java.io.File

object MediaSaver {
    const val DEFAULT_LABEL = "Download/Nazzel"
    private const val TREE_KEY = "save_tree"

    private fun prefs(ctx: Context) = ctx.getSharedPreferences("app", Context.MODE_PRIVATE)

    /** Folder chosen by the user, or null when downloads go to the default MediaStore folders. */
    fun tree(ctx: Context): Uri? = prefs(ctx).getString(TREE_KEY, null)?.let { Uri.parse(it) }

    fun setTree(ctx: Context, uri: Uri?) {
        tree(ctx)?.let { old ->
            if (old != uri) runCatching {
                ctx.contentResolver.releasePersistableUriPermission(
                    old, Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                )
            }
        }
        prefs(ctx).edit().apply { if (uri == null) remove(TREE_KEY) else putString(TREE_KEY, uri.toString()) }.apply()
    }

    fun label(ctx: Context): String {
        val tree = tree(ctx) ?: return DEFAULT_LABEL
        val id = runCatching { DocumentsContract.getTreeDocumentId(tree) }.getOrNull() ?: return DEFAULT_LABEL
        val (volume, path) = id.split(":", limit = 2).let { it[0] to it.getOrElse(1) { "" } }
        return if (volume == "primary") path.ifEmpty { "/" } else "$volume/$path"
    }

    fun save(ctx: Context, file: File, displayName: String, mime: String): Uri {
        val tree = tree(ctx)
        if (tree != null) {
            runCatching { return saveToTree(ctx, tree, file, displayName, mime) }
        }
        return if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) saveLegacy(ctx, file, displayName, mime)
        else saveToMediaStore(ctx, file, displayName, mime)
    }

    /** Android 9 has no MediaStore.Downloads or RELATIVE_PATH, so the file is written to the shared folder directly. */
    @Suppress("DEPRECATION")
    private fun saveLegacy(ctx: Context, file: File, displayName: String, mime: String): Uri {
        check(ctx.checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED) {
            "storage permission not granted"
        }
        val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "Nazzel")
        check(dir.isDirectory || dir.mkdirs()) { "could not create ${dir.path}" }
        val target = freeName(dir, displayName)
        try {
            file.copyTo(target)
        } catch (e: Exception) {
            target.delete()
            throw e
        }
        // A MediaStore row gives the file a content:// address that viewers and the share sheet accept.
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DATA, target.absolutePath)
            put(MediaStore.MediaColumns.DISPLAY_NAME, target.name)
            put(MediaStore.MediaColumns.MIME_TYPE, mime)
            put(MediaStore.MediaColumns.SIZE, target.length())
        }
        val uri = ctx.contentResolver.insert(MediaStore.Files.getContentUri("external"), values)
        if (uri == null) {
            target.delete()
            error("MediaStore insert failed")
        }
        MediaScannerConnection.scanFile(ctx, arrayOf(target.absolutePath), arrayOf(mime), null)
        return uri
    }

    /** MediaStore renames a clash on its own; a plain folder would overwrite the earlier download. */
    private fun freeName(dir: File, name: String): File {
        var candidate = File(dir, name)
        var n = 1
        while (candidate.exists()) {
            candidate = File(dir, "${name.substringBeforeLast('.')} ($n).${name.substringAfterLast('.', "")}".trimEnd('.'))
            n++
        }
        return candidate
    }

    private fun saveToTree(ctx: Context, tree: Uri, file: File, displayName: String, mime: String): Uri {
        val resolver = ctx.contentResolver
        val root = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree))
        // A generic type keeps the provider from appending its own extension to names like .m4a.
        val doc = DocumentsContract.createDocument(resolver, root, "application/octet-stream", displayName)
            ?: error("could not create $displayName in the chosen folder")
        try {
            resolver.openOutputStream(doc)!!.use { out -> file.inputStream().use { it.copyTo(out) } }
        } catch (e: Exception) {
            runCatching { DocumentsContract.deleteDocument(resolver, doc) }
            throw e
        }
        val id = DocumentsContract.getDocumentId(doc)
        if (id.startsWith("primary:")) {
            MediaScannerConnection.scanFile(
                ctx, arrayOf("/storage/emulated/0/" + id.removePrefix("primary:")), arrayOf(mime), null
            )
        }
        return doc
    }

    private fun saveToMediaStore(ctx: Context, file: File, displayName: String, mime: String): Uri {
        val resolver = ctx.contentResolver
        // Only the Downloads collection accepts a folder under Download for both video and audio.
        val collection = MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, displayName)
            put(MediaStore.MediaColumns.MIME_TYPE, mime)
            put(MediaStore.MediaColumns.RELATIVE_PATH, "Download/Nazzel")
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val uri = resolver.insert(collection, values) ?: error("MediaStore insert failed")
        try {
            resolver.openOutputStream(uri)!!.use { out -> file.inputStream().use { it.copyTo(out) } }
            resolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
        } catch (e: Exception) {
            resolver.delete(uri, null, null)
            throw e
        }
        return uri
    }

    /** Removes the diagnostics files that versions before 1.3.0 wrote to Download/Nazzel. */
    fun purgeOldLogs(ctx: Context) {
        val marker = prefs(ctx)
        if (marker.getBoolean("old_logs_purged", false)) return
        runCatching {
            ctx.contentResolver.delete(
                MediaStore.Downloads.EXTERNAL_CONTENT_URI,
                "${MediaStore.MediaColumns.DISPLAY_NAME} LIKE ? AND ${MediaStore.MediaColumns.RELATIVE_PATH} LIKE ?",
                arrayOf("nazzel-log-%.txt", "Download/Nazzel%")
            )
        }
        marker.edit().putBoolean("old_logs_purged", true).apply()
    }

    fun delete(ctx: Context, uri: String): Boolean {
        val target = Uri.parse(uri)
        return runCatching {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q && !DocumentsContract.isDocumentUri(ctx, target)) {
                // Before Android 10 deleting the row leaves the file behind, so the file goes first.
                ctx.contentResolver.query(target, arrayOf(MediaStore.MediaColumns.DATA), null, null, null)?.use {
                    @Suppress("DEPRECATION")
                    if (it.moveToFirst()) File(it.getString(0)).delete()
                }
            }
            if (DocumentsContract.isDocumentUri(ctx, target)) DocumentsContract.deleteDocument(ctx.contentResolver, target)
            else ctx.contentResolver.delete(target, null, null) > 0
        }.getOrDefault(false)
    }
}
