package edu.hdu.silverguard.service

import android.content.Context
import android.speech.tts.TextToSpeech
import edu.hdu.silverguard.SilverGuardApp
import java.util.Locale

object SpeechHelper {
    @Volatile
    private var tts: TextToSpeech? = null

    @Volatile
    private var ready: Boolean = false

    @Volatile
    private var pendingText: String? = null

    fun init(context: Context) {
        if (tts != null) return
        synchronized(this) {
            if (tts != null) return
            tts = TextToSpeech(context.applicationContext) { status ->
                if (status == TextToSpeech.SUCCESS) {
                    val engine = tts
                    if (engine != null) {
                        val res = engine.setLanguage(Locale.CHINA)
                        if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) {
                            engine.setLanguage(Locale.SIMPLIFIED_CHINESE)
                        }
                        engine.setSpeechRate(0.90f)
                        engine.setPitch(1.0f)
                        ready = true
                        pendingText?.let { queued ->
                            pendingText = null
                            speakInternal(queued)
                        }
                    }
                }
            }
        }
    }

    fun speak(context: Context, text: String, force: Boolean = false) {
        val clean = text.trim()
        if (clean.isBlank()) return
        if (!force && !SilverGuardApp.instance.prefs.ttsEnabled) return
        if (tts == null) {
            pendingText = clean
            init(context)
            return
        }
        if (!ready) {
            pendingText = clean
            return
        }
        speakInternal(clean)
    }

    private fun speakInternal(text: String) {
        try {
            tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "sg_${System.currentTimeMillis()}")
        } catch (_: Exception) {
            // Ignore TTS hardware absence on stripped emulators
        }
    }

    fun stop() {
        try {
            tts?.stop()
        } catch (_: Exception) {
        }
    }
}
