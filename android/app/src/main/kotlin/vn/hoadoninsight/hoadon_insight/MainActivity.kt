package vn.hoadoninsight.hoadon_insight

import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.util.concurrent.CancellationException
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference

class MainActivity : FlutterActivity() {
    private val ocrExecutor = Executors.newSingleThreadExecutor()
    private var stream: LocalSpeechToTextEngine.PcmStream? = null
    private val sttExecutor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())
    // Engines are created and used only on their executor thread; onDestroy closes them
    // after the running task has finished (see onDestroy).
    @Volatile private var localOcrEngine: LocalReceiptOcrEngine? = null
    @Volatile private var localSttEngine: LocalSpeechToTextEngine? = null
    // Cancel flag of the most recent OCR request; `cancelRecognize` flips it.
    private val ocrCancel = AtomicReference<AtomicBoolean?>(null)
    // AI Lab device benchmark; only reads files inside <external files>/bench.
    private var deviceBench: DeviceBench? = null

    private val bankPackages = mapOf(
        "mb" to "com.mbmobile",
        "icb" to "com.vietinbank.ipay",
        "bidv" to "com.vnpay.bidv",
        "acb" to "mobile.acb.com.vn",
        "ocb" to "vn.com.ocb.awe",
        "vcb" to "com.VCB",
        "tcb" to "vn.com.techcombank.bb.app",
    )

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        deviceBench = DeviceBench(applicationContext).also {
            it.register(flutterEngine.dartExecutor.binaryMessenger)
        }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "hoadoninsight/local_ocr")
            .setMethodCallHandler { call, result ->
                if (call.method == "cancelRecognize") {
                    ocrCancel.get()?.set(true)
                    result.success(null)
                    return@setMethodCallHandler
                }
                if (call.method != "recognizeReceipt") {
                    result.notImplemented()
                    return@setMethodCallHandler
                }
                val bytes = call.argument<ByteArray>("bytes")
                if (bytes == null || bytes.isEmpty()) {
                    result.error("invalid_args", "Missing receipt image bytes", null)
                    return@setMethodCallHandler
                }
                val cancelFlag = AtomicBoolean(false)
                ocrCancel.set(cancelFlag)
                ocrExecutor.execute {
                    try {
                        val engine = localOcrEngine ?: LocalReceiptOcrEngine(applicationContext).also {
                            localOcrEngine = it
                        }
                        val ocr = engine.recognizeReceipt(bytes, cancelFlag)
                        val payload = mapOf(
                            "imageWidth" to ocr.imageWidth,
                            "imageHeight" to ocr.imageHeight,
                            "rotation" to ocr.rotation,
                            "detMs" to ocr.detMs,
                            "recMs" to ocr.recMs,
                            "kieMs" to ocr.kieMs,
                            "totalMs" to (ocr.detMs + ocr.recMs + ocr.kieMs),
                            "modelName" to ocr.modelName,
                            "lines" to ocr.lines.map { line ->
                                buildMap<String, Any?> {
                                    put("text", line.text)
                                    put("confidence", line.confidence)
                                    put("x1", line.x1)
                                    put("y1", line.y1)
                                    put("x2", line.x2)
                                    put("y2", line.y2)
                                    if (line.kieProbs != null) {
                                        put("kieProbs", line.kieProbs)
                                    }
                                }
                            },
                        )
                        mainHandler.post { result.success(payload) }
                    } catch (e: CancellationException) {
                        mainHandler.post { result.error("cancelled", "OCR cancelled", null) }
                    } catch (e: OutOfMemoryError) {
                        mainHandler.post {
                            result.error("image_too_large", "Ảnh quá lớn để xử lý trên thiết bị này", null)
                        }
                    } catch (e: Throwable) {
                        mainHandler.post {
                            result.error("local_ocr_failed", e.message ?: "Local OCR error", null)
                        }
                    }
                }
            }

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "hoadoninsight/local_stt")
            .setMethodCallHandler { call, result ->
                if (call.method !in listOf("transcribeWav", "beginPcm", "appendPcm", "endPcm", "cancelPcm")) {
                    result.notImplemented()
                    return@setMethodCallHandler
                }
                val bytes = call.argument<ByteArray>("bytes")
                val locale = call.argument<String>("locale") ?: "vi-VN"
                if (call.method in listOf("transcribeWav", "appendPcm") && (bytes == null || bytes.isEmpty())) {
                    result.error("invalid_args", "Missing WAV audio bytes", null)
                    return@setMethodCallHandler
                }
                sttExecutor.execute {
                    try {
                        val fast = packageName.endsWith(".dev.voicebench")
                        val engine = localSttEngine ?: (if (fast) {
                            LocalSpeechToTextEngine(applicationContext,
                                reuseDecoderTensor = true, optimized = true, smallThreads = 1)
                        } else {
                            ModelSet.speechEngine(applicationContext)
                        }).also {
                            localSttEngine = it
                        }
                        if (call.method != "transcribeWav") check(fast)
                        val stt = when (call.method) {
                            "beginPcm" -> {
                                stream?.close()
                                engine.ensureInitialized()
                                stream = engine.PcmStream(FloatArray(32 * 16000))
                                null
                            }
                            "appendPcm" -> { checkNotNull(stream).append(checkNotNull(bytes)); null }
                            "cancelPcm" -> { stream?.close(); stream = null; null }
                            "endPcm" -> checkNotNull(stream).also { stream = null }.use { it.finish() }
                            else -> engine.transcribeWav(checkNotNull(bytes), locale)
                        }
                        if (stt == null) {
                            mainHandler.post { result.success(null) }
                            return@execute
                        }
                        val payload = mapOf(
                            "text" to stt.text,
                            "audioMs" to stt.audioMs,
                            "vadMs" to stt.vadMs,
                            "encodeMs" to stt.encodeMs,
                            "decodeMs" to stt.decodeMs,
                            "totalMs" to stt.totalMs,
                            "modelName" to stt.modelName,
                        )
                        mainHandler.post { result.success(payload) }
                    } catch (e: Throwable) {
                        stream?.close()
                        stream = null
                        mainHandler.post {
                            result.error("local_stt_failed", e.message ?: "Local STT error", null)
                        }
                    }
                }
            }

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "hoadoninsight/bank_apps")
            .setMethodCallHandler { call, result ->
                if (call.method == "openBankApp") {
                    val packageName = bankPackages[call.argument<String>("appId")]
                    if (packageName == null) {
                        result.success(false)
                        return@setMethodCallHandler
                    }
                    val intent = packageManager.getLaunchIntentForPackage(packageName)
                    try {
                        if (intent == null || intent.resolveActivity(packageManager) == null) {
                            result.success(false)
                        } else {
                            startActivity(intent)
                            result.success(true)
                        }
                    } catch (_: ActivityNotFoundException) {
                        result.success(false)
                    } catch (_: SecurityException) {
                        result.success(false)
                    }
                    return@setMethodCallHandler
                }
                if (call.method == "openPaymentPage") {
                    val uri = Uri.parse(call.argument<String>("url") ?: "")
                    if (uri.scheme != "https" || uri.host != "dl.vietqr.io" || uri.path != "/pay") {
                        result.error("invalid_url", "Invalid payment page", null)
                        return@setMethodCallHandler
                    }
                    val providers = packageManager.queryIntentServices(
                        Intent("android.support.customtabs.action.CustomTabsService"), 0,
                    ).map { it.serviceInfo.packageName }
                    val viewIntent = Intent(Intent.ACTION_VIEW, uri)
                    viewIntent.addCategory(Intent.CATEGORY_BROWSABLE)
                    val defaultBrowser = packageManager.resolveActivity(
                        viewIntent, PackageManager.MATCH_DEFAULT_ONLY,
                    )?.activityInfo?.packageName
                    val handlers = packageManager.queryIntentActivities(
                        viewIntent, PackageManager.MATCH_DEFAULT_ONLY,
                    ).map { it.activityInfo.packageName }.toSet()
                    val knownBrowsers = listOf(
                        "com.android.chrome",
                        "com.sec.android.app.sbrowser",
                        "com.huawei.browser",
                        "com.android.browser",
                        "com.heytap.browser",
                        "com.vivo.browser",
                        "org.mozilla.firefox",
                        "com.microsoft.emmx",
                        "com.brave.browser",
                        "com.opera.browser",
                    )
                    val browser = providers.firstOrNull { it == defaultBrowser }
                        ?: providers.sorted().firstOrNull()
                        ?: (listOfNotNull(defaultBrowser) + knownBrowsers)
                            .firstOrNull { it in handlers && it in knownBrowsers }
                    if (browser == null) {
                        result.success(false)
                        return@setMethodCallHandler
                    }
                    // A pinned Custom Tabs provider avoids Android's generic URL chooser.
                    viewIntent.setPackage(browser)
                    if (browser in providers) {
                        viewIntent.putExtras(Bundle().apply {
                            putBinder("android.support.customtabs.extra.SESSION", null)
                        })
                    }
                    try {
                        startActivity(viewIntent)
                        result.success(true)
                    } catch (_: ActivityNotFoundException) {
                        result.success(false)
                    } catch (_: SecurityException) {
                        result.success(false)
                    }
                    return@setMethodCallHandler
                }
                if (call.method != "installedBankAppIds") {
                    result.notImplemented()
                    return@setMethodCallHandler
                }
                val installed = bankPackages.filterValues { packageName ->
                    try {
                        packageManager.getApplicationInfo(packageName, 0).enabled
                    } catch (_: android.content.pm.PackageManager.NameNotFoundException) {
                        false
                    }
                }.keys.toList()
                result.success(installed)
            }
    }

    override fun onDestroy() {
        deviceBench?.dispose()
        deviceBench = null
        ocrCancel.get()?.set(true)
        // Interrupt queued work, then close the ONNX sessions only once the task that may be
        // using them has finished; closing under a running inference crashes natively.
        ocrExecutor.shutdownNow()
        sttExecutor.shutdownNow()
        val ocrEngine = localOcrEngine
        val sttEngine = localSttEngine
        localOcrEngine = null
        localSttEngine = null
        if (ocrEngine != null || sttEngine != null) {
            Thread {
                ocrExecutor.awaitTermination(10, TimeUnit.SECONDS)
                if (sttExecutor.awaitTermination(10, TimeUnit.SECONDS)) stream?.close()
                ocrEngine?.close()
                sttEngine?.close()
            }.apply { isDaemon = true }.start()
        }
        super.onDestroy()
    }
}
