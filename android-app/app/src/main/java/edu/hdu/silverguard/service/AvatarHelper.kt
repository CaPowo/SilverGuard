package edu.hdu.silverguard.service

import android.content.Context
import android.graphics.*
import android.net.Uri
import android.util.Base64
import java.io.ByteArrayOutputStream
import kotlin.math.min

/**
 * Decodes/encodes guardian face photos so illiterate elders immediately recognize their child's face
 * on every safety prompt and voice broadcast card.
 */
object AvatarHelper {

    fun decodeCircularBitmap(dataUri: String?, sizePx: Int, borderColor: Int = Color.parseColor("#2D6A4F")): Bitmap? {
        if (dataUri.isNullOrBlank()) return null
        return try {
            val commaIdx = dataUri.indexOf(',')
            val b64 = if (commaIdx >= 0) dataUri.substring(commaIdx + 1) else dataUri
            val bytes = Base64.decode(b64, Base64.DEFAULT)
            val raw = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return null
            val cropped = centerCropSquare(raw, sizePx)
            if (cropped !== raw) raw.recycle()
            makeCircularWithRing(cropped, sizePx, borderColor)
        } catch (_: Exception) {
            null
        }
    }

    fun createFallbackPortraitBitmap(
        name: String,
        sizePx: Int,
        accentColor: Int = Color.parseColor("#2D6A4F")
    ): Bitmap {
        val out = Bitmap.createBitmap(sizePx, sizePx, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(out)
        val cx = sizePx / 2f
        val cy = sizePx / 2f
        val radius = sizePx / 2f

        val bgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.parseColor("#EFE6D2")
            style = Paint.Style.FILL
        }
        canvas.drawCircle(cx, cy, radius - 4f, bgPaint)

        // Friendly warm silhouette + initial letter for immediate family recognition before photo upload
        val silPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = accentColor
            alpha = 42
        }
        canvas.drawCircle(cx, sizePx * 0.36f, sizePx * 0.16f, silPaint)
        canvas.drawOval(
            RectF(sizePx * 0.2f, sizePx * 0.56f, sizePx * 0.8f, sizePx * 1.05f),
            silPaint
        )

        val initial = name.trim().firstOrNull()?.toString() ?: "家"
        val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = accentColor
            textSize = sizePx * 0.40f
            typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
            textAlign = Paint.Align.CENTER
        }
        val fm = textPaint.fontMetrics
        val textY = cy - (fm.ascent + fm.descent) / 2f
        canvas.drawText(initial, cx, textY, textPaint)

        val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = accentColor
            style = Paint.Style.STROKE
            strokeWidth = sizePx * 0.055f
        }
        canvas.drawCircle(cx, cy, radius - ringPaint.strokeWidth / 2f, ringPaint)
        return out
    }

    fun encodeUriToAvatarDataUri(context: Context, uri: Uri): String? {
        return try {
            val raw = context.contentResolver.openInputStream(uri)?.use { stream ->
                BitmapFactory.decodeStream(stream)
            } ?: return null
            val square = centerCropSquare(raw, 240)
            if (square !== raw) raw.recycle()
            val baos = ByteArrayOutputStream()
            square.compress(Bitmap.CompressFormat.JPEG, 84, baos)
            square.recycle()
            val b64 = Base64.encodeToString(baos.toByteArray(), Base64.NO_WRAP)
            "data:image/jpeg;base64,$b64"
        } catch (_: Exception) {
            null
        }
    }

    private fun centerCropSquare(src: Bitmap, targetSize: Int): Bitmap {
        val side = min(src.width, src.height).coerceAtLeast(1)
        val x = (src.width - side) / 2
        val y = (src.height - side) / 2
        val square = Bitmap.createBitmap(src, x, y, side, side)
        if (side == targetSize) return square
        val scaled = Bitmap.createScaledBitmap(square, targetSize, targetSize, true)
        if (scaled !== square) square.recycle()
        return scaled
    }

    private fun makeCircularWithRing(square: Bitmap, sizePx: Int, borderColor: Int): Bitmap {
        val out = Bitmap.createBitmap(sizePx, sizePx, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(out)
        val radius = sizePx / 2f
        val ringWidth = sizePx * 0.055f

        val shader = BitmapShader(square, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP)
        val imgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { this.shader = shader }
        canvas.drawCircle(radius, radius, radius - ringWidth, imgPaint)

        val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = borderColor
            style = Paint.Style.STROKE
            strokeWidth = ringWidth
        }
        canvas.drawCircle(radius, radius, radius - ringWidth / 2f, ringPaint)
        square.recycle()
        return out
    }
}
