package com.schnellvpn.app

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Authenticated encryption for secrets stored in SharedPreferences/cache files.
 *
 * Envelope encryption keeps large payloads fast:
 * - a random AES-256 data key (DEK) encrypts profiles/subscriptions in software
 *   (microseconds per save, safe to call from the UI thread);
 * - only the 32-byte DEK is wrapped by the Android Keystore AES-256-GCM key that
 *   never leaves the Keystore, and the wrapped DEK is cached in memory;
 * - a backup, rooted-file copy or another app cannot unwrap the DEK.
 *
 * Format: `enc:v2:<iv>:<ciphertext>` (Base64 parts, software AES-GCM).
 * Values written by 1.8.0/1.8.1 used `enc:v1:` (payload encrypted directly by
 * the Keystore key); they are still decrypted for a seamless upgrade and are
 * rewritten as v2 on the next save. Plain strings from older releases are
 * returned unchanged on read.
 */
object SecretBox {
    private const val KEY_ALIAS = "schnellvpn_secretbox_v1"
    private const val WRAP_PREFS = "schnellvpn_secretbox"
    private const val WRAP_KEY = "wrapped_dek_v1"
    private const val PREFIX_V1 = "enc:v1:"
    private const val PREFIX_V2 = "enc:v2:"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"
    private const val TAG_BITS = 128
    private const val DEK_BYTES = 32

    private val lock = Any()
    private val random = SecureRandom()

    @Volatile
    private var dataKey: SecretKey? = null

    private fun keyStoreKey(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES,
            "AndroidKeyStore"
        )
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .setKeySize(256)
                .build()
        )
        return generator.generateKey()
    }

    private fun wrapWithKeystore(plain: ByteArray): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, keyStoreKey())
        val body = cipher.doFinal(plain)
        val iv = Base64.encodeToString(cipher.iv, Base64.NO_WRAP)
        return iv + ":" + Base64.encodeToString(body, Base64.NO_WRAP)
    }

    private fun unwrapWithKeystore(stored: String): ByteArray {
        val parts = stored.split(":", limit = 2)
        if (parts.size != 2) throw IllegalArgumentException("malformed wrapped key")
        val iv = Base64.decode(parts[0], Base64.NO_WRAP)
        val body = Base64.decode(parts[1], Base64.NO_WRAP)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, keyStoreKey(), GCMParameterSpec(TAG_BITS, iv))
        return cipher.doFinal(body)
    }

    private fun dataKey(context: Context): SecretKey {
        dataKey?.let { return it }
        synchronized(lock) {
            dataKey?.let { return it }
            val prefs = context.applicationContext
                .getSharedPreferences(WRAP_PREFS, Context.MODE_PRIVATE)
            val existing = prefs.getString(WRAP_KEY, null)
            var raw: ByteArray? = if (existing != null) {
                runCatching { unwrapWithKeystore(existing) }.getOrNull()
            } else null
            if (raw == null || raw.size != DEK_BYTES) {
                raw = ByteArray(DEK_BYTES).also { random.nextBytes(it) }
                val wrapped = wrapWithKeystore(raw)
                prefs.edit().putString(WRAP_KEY, wrapped).apply()
            }
            val key = SecretKeySpec(raw, "AES")
            dataKey = key
            return key
        }
    }

    /** Encrypts [plaintext] and returns `enc:v2:<iv>:<ciphertext>` (Base64 parts). */
    fun encrypt(context: Context, plaintext: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, dataKey(context))
        val ciphertext = cipher.doFinal(plaintext.toByteArray(StandardCharsets.UTF_8))
        val iv = Base64.encodeToString(cipher.iv, Base64.NO_WRAP)
        val body = Base64.encodeToString(ciphertext, Base64.NO_WRAP)
        return PREFIX_V2 + iv + ":" + body
    }

    /**
     * Decrypts v2 (software key wrapped by the Keystore) and legacy v1 values.
     * Legacy plaintext values are returned unchanged; tampered/corrupt values
     * return null.
     */
    fun decrypt(context: Context, stored: String?): String? {
        if (stored == null) return null
        if (!stored.startsWith(PREFIX_V1) && !stored.startsWith(PREFIX_V2)) return stored
        return try {
            val body = stored.substring(PREFIX_V1.length)
            val parts = body.split(":", limit = 2)
            if (parts.size != 2) return null
            val iv = Base64.decode(parts[0], Base64.NO_WRAP)
            val ciphertext = Base64.decode(parts[1], Base64.NO_WRAP)
            val key = if (stored.startsWith(PREFIX_V2)) dataKey(context) else keyStoreKey()
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(TAG_BITS, iv))
            String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8)
        } catch (e: Exception) {
            null
        }
    }
}
