package vn.hoadoninsight.hoadon_insight

import android.app.Activity
import android.os.Bundle
import android.view.WindowManager
import android.widget.TextView
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import kotlin.concurrent.thread

class VoiceBenchActivity : Activity() {
    // Feed 16 kHz PCM every 32 ms. Match VoiceActivity sampling on a 200 ms clock.
    private fun replay(engine: LocalSpeechToTextEngine, wav: ByteArray, row: JSONObject): LocalSpeechResult {
        val pcm = engine.parseWavTo16kMono(wav)
        val audio = pcm.copyOf(pcm.size + 3 * 16000)
        val window = 3200
        val lastActive = pcm.indexOfLast { kotlin.math.abs(it) > 0.01f } + 1
        var next = window
        var candidate = -1
        var last = -1
        var pos = 0
        val start = System.nanoTime()
        return engine.PcmStream(audio).use { stream ->
            while (pos < audio.size) {
                pos = minOf(pos + 512, next, audio.size)
                val wait = start + pos * 62500L - System.nanoTime()
                if (wait > 0) Thread.sleep(wait / 1000000, (wait % 1000000).toInt())
                stream.advance(pos)
                if (pos == next) {
                    val active = (pos-window until pos).any { kotlin.math.abs(audio[it]) > 0.01f }
                    if (active) {
                        if (candidate < 0) candidate = pos
                        if (pos-candidate >= 2400) last = pos
                    } else candidate = -1
                    if (last >= 0 && pos-last >= 24000) break
                    next += window
                }
            }
            val stop = System.nanoTime()
            val result = stream.finish()
            val end = System.nanoTime()
            row.put("early", pos < lastActive).put("noStop", last < 0 || pos-last < 24000)
                .put("stopMs",pos/16.0).put("postStopMs",(end-stop)/1e6)
                .put("responseMs",(end-start)/1e6-lastActive/16.0)
            result
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val label = TextView(this).apply { textSize = 22f; gravity = android.view.Gravity.CENTER }
        setContentView(label)
        val mode = intent.getStringExtra("mode") ?: "ready"
        val root = File(checkNotNull(getExternalFilesDir(null)), "voice_v1")
        val input = File(root, "input").apply { mkdirs() }
        label.text = "Finmi • Voice STT\n$mode"
        if (mode == "ready") return
        require(mode in listOf("smoke", "V1", "V2", "V3", "V4", "Live", "Tune", "Control", "V5A", "V5B", "V5C"))
        val run = requireNotNull(intent.getStringExtra("run"))
        require(run.matches(Regex("[0-9_]+")))
        val dir = File(root, "$run/$mode")
        check(dir.mkdirs())
        thread {
            try {
                val fp = mode == "V1"
                val precision = if (fp) "fp32" else "int8"
                val live = mode == "Live"
                val memory = mode == "Control" || mode.startsWith("V5")
                val fast = memory || live || mode == "V4" || mode == "Tune"
                val full = memory && intent.getBooleanExtra("full", false)
                val count = when (mode) {
                    "Live" -> 108
                    "Tune" -> 12
                    "Control", "V5A", "V5B", "V5C" -> if (full) 2500 else 120
                    "smoke" -> 2
                    else -> 2500
                }
                val threads = intent.getStringExtra("threads") ?: if (fast) "1411" else "2422"
                require(threads in listOf("2422","1411","1211","1421"))
                val enc = threads[1].digitToInt()
                val bench = DeviceBench(applicationContext)
                val meta = JSONObject(bench.deviceInfo()).put("start", JSONObject(bench.sample()))
                    .put("threads", enc).put("layout", threads).put("mode", mode).put("precision", precision)
                fun snapshot(): JSONObject = JSONObject(bench.sample()).put("pssKb", android.os.Debug.getPss())
                val stages = JSONObject()
                val arenaOff = mode == "V5A" || mode == "V5C"
                val reuse = mode == "V5B" || mode == "V5C"
                if (memory) {
                    require(threads == "2422")
                    stages.put("base", snapshot())
                    meta.put("stages", stages).put("arenaOff", arenaOff).put("reuse", reuse)
                }
                val hashes = JSONObject()
                val cache = File(cacheDir, "voice_models")
                // Force fresh copies in the isolated benchmark package, outside timed inference.
                val names = listOf("silero_vad.onnx") + listOf("encoder","decoder","joiner").map {
                    "zipformer_${it}_$precision.onnx"
                }
                for (name in names) {
                    val f = File(cache, name)
                    check(!f.exists() || f.delete())
                }
                val engine = LocalSpeechToTextEngine(applicationContext, enc, fp,
                    reuseDecoderTensor = fast || mode == "V3", optimized = fast,
                    smallThreads = threads[0].digitToInt(), joinerThreads = threads[3].digitToInt(),
                    decoderThreads = threads[2].digitToInt(), disableArena = arenaOff, reuseBuffers = reuse)
                val start = System.nanoTime()
                engine.ensureInitialized { if (memory) stages.put(it, snapshot()) }
                meta.put("initMs", (System.nanoTime() - start) / 1e6)
                for (name in names) {
                    val digest = MessageDigest.getInstance("SHA-256")
                    File(cache, name).inputStream().use { stream ->
                        val buf = ByteArray(65536)
                        while (true) {
                            val n = stream.read(buf)
                            if (n < 0) break
                            digest.update(buf, 0, n)
                        }
                    }
                    hashes.put(name, digest.digest().joinToString("") { "%02x".format(it) })
                }
                meta.put("sha256", hashes)
                File(dir, "meta.json").writeText(meta.toString())
                val files = if (memory && !full) File(input,"memory.txt").readLines() else if (mode in listOf("smoke", "Live", "Tune")) File(input,"$mode.txt").readLines()
                    else (1..count).map { "v1_" + it.toString().padStart(4,'0') + ".wav" }
                check(files.size == count && files.all { it.matches(Regex("v1_[0-9]{4}[.]wav")) })
                engine.transcribeWav(File(input,files.first()).readBytes())
                if (memory) stages.put("warm", snapshot())
                File(dir,"voice.jsonl").bufferedWriter().use { writer ->
                    for ((i,name) in files.withIndex()) {
                        val row = JSONObject().put("file", name)
                        try {
                            val wav = File(input,name).readBytes()
                            val cpu = if (memory) android.os.Process.getElapsedCpuTime() else 0L
                            val t = System.nanoTime()
                            val r = if (live) replay(engine, wav, row) else engine.transcribeWav(wav)
                            row.put("ms", (System.nanoTime()-t)/1e6).put("text", r.text)
                                .put("audioMs",r.audioMs).put("vadMs",r.vadMs)
                                .put("encodeMs",r.encodeMs).put("decodeMs",r.decodeMs)
                                .put("model",r.modelName).put("parseMs",r.parseMs)
                                .put("fbankMs",r.fbankMs).put("encoderMs",r.encoderMs)
                                .put("decoderMs",r.decoderMs).put("joinerMs",r.joinerMs)
                            if (memory) row.put("cpuMs", android.os.Process.getElapsedCpuTime() - cpu)
                        } catch (e: Exception) {
                            row.put("error",e.toString())
                        }
                        row.put("memory", if (memory) snapshot() else JSONObject(bench.sample()))
                        writer.appendLine(row.toString())
                        if (i % 10 == 0 || i == count-1) {
                            writer.flush()
                            runOnUiThread { label.text = "Finmi • $mode • $precision\n${i+1} / $count" }
                        }
                    }
                }
                meta.put("end", JSONObject(bench.sample()))
                engine.close()
                if (memory) {
                    stages.put("closed", snapshot())
                    Thread.sleep(1500)
                    stages.put("after1500", snapshot())
                }
                File(dir,"done.json").writeText(meta.toString())
            } catch (e: Throwable) {
                File(dir,"error.txt").writeText(e.stackTraceToString())
            }
        }
    }
}
