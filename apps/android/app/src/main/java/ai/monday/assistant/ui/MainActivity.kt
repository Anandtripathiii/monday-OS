package ai.monday.assistant.ui

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import ai.monday.assistant.voice.MondayOverlayService
import org.json.JSONObject
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {
    private var webView: WebView? = null
    private var pendingWebPerm: PermissionRequest? = null
    private val ioExecutor = Executors.newSingleThreadExecutor()

    private val permLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { results ->
        pendingWebPerm?.let { req ->
            val micOk = results[Manifest.permission.RECORD_AUDIO] == true ||
                ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
            if (micOk) req.grant(req.resources) else req.deny()
            pendingWebPerm = null
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val prefs = getSharedPreferences("monday_prefs", Context.MODE_PRIVATE)
        val savedUrl = prefs.getString("pc_url", "") ?: ""

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.parseColor("#0B0909"))
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        }

        val wv = WebView(this).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f)
            setBackgroundColor(Color.parseColor("#0B0909"))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.databaseEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false
            settings.cacheMode = WebSettings.LOAD_DEFAULT
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                    return false
                }
            }
            webChromeClient = object : WebChromeClient() {
                override fun onPermissionRequest(request: PermissionRequest) {
                    val needsMic = request.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)
                    if (needsMic && ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                        pendingWebPerm = request
                        permLauncher.launch(arrayOf(Manifest.permission.RECORD_AUDIO))
                    } else {
                        request.grant(request.resources)
                    }
                }
            }
        }
        webView = wv

        // Clean splash/offline view (no manual IP form shown unless offline + user taps Manual)
        val splash = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(56, 96, 56, 56)
            setBackgroundColor(Color.parseColor("#0B0909"))
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        }
        val title = TextView(this).apply {
            text = "MONDAY"
            textSize = 26f
            gravity = Gravity.CENTER
            setTextColor(Color.WHITE)
        }
        val statusText = TextView(this).apply {
            text = "Starting..."
            textSize = 14f
            gravity = Gravity.CENTER
            setTextColor(Color.parseColor("#B5AAAA"))
            setPadding(0, 16, 0, 28)
        }
        val retryBtn = Button(this).apply {
            text = "Retry"
            visibility = View.GONE
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.parseColor("#FF5A4F"))
        }
        val bubbleBtn = Button(this).apply {
            text = "Enable Quick Bubble"
            visibility = View.GONE
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.parseColor("#241F1F"))
            setOnClickListener {
                if (!Settings.canDrawOverlays(this@MainActivity)) {
                    startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
                } else {
                    startService(Intent(this@MainActivity, MondayOverlayService::class.java))
                }
            }
        }
        val manualBox = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
            setPadding(0, 24, 0, 0)
        }
        val urlInput = EditText(this).apply {
            setText(savedUrl)
            setHint("http://192.168.x.x:8765")
            setTextColor(Color.WHITE)
            setHintTextColor(Color.parseColor("#776E6E"))
            setBackgroundColor(Color.parseColor("#181414"))
            setPadding(24, 20, 24, 20)
        }
        val manualConnectBtn = Button(this).apply {
            text = "Connect"
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.parseColor("#FF5A4F"))
            setOnClickListener {
                val raw = urlInput.text.toString().trim()
                if (raw.isNotEmpty()) {
                    val normalized = if (raw.startsWith("http://") || raw.startsWith("https://")) raw else "http://$raw"
                    val baseOnly = Uri.parse(normalized).let { "${it.scheme}://${it.encodedAuthority}" }
                    prefs.edit().putString("pc_url", baseOnly).apply()
                    splash.visibility = View.GONE
                    wv.visibility = View.VISIBLE
                    wv.loadUrl(normalized)
                }
            }
        }
        manualBox.addView(urlInput)
        manualBox.addView(manualConnectBtn)

        val manualToggle = TextView(this).apply {
            text = "Enter host manually"
            textSize = 12.5f
            gravity = Gravity.CENTER
            visibility = View.GONE
            setTextColor(Color.parseColor("#8A8080"))
            setPadding(0, 20, 0, 0)
            setOnClickListener {
                manualBox.visibility = if (manualBox.visibility == View.VISIBLE) View.GONE else View.VISIBLE
            }
        }

        splash.addView(title)
        splash.addView(statusText)
        splash.addView(retryBtn)
        splash.addView(bubbleBtn)
        splash.addView(manualToggle)
        splash.addView(manualBox)

        root.addView(splash)
        root.addView(wv)
        setContentView(root)

        requestInitialPhonePermissions()

        val startDiscovery = {
            statusText.text = "Starting..."
            retryBtn.visibility = View.GONE
            bubbleBtn.visibility = View.GONE
            manualToggle.visibility = View.GONE
            ioExecutor.execute {
                val discovered = discoverMondayOnLan()
                runOnUiThread {
                    val target = discovered ?: savedUrl
                    if (target.isNotEmpty()) {
                        if (discovered != null) {
                            prefs.edit().putString("pc_url", discovered).apply()
                        }
                        splash.visibility = View.GONE
                        wv.visibility = View.VISIBLE
                        wv.loadUrl(target)
                    } else {
                        statusText.text = "Open MONDAY on your PC (same Wi-Fi), then tap Retry."
                        retryBtn.visibility = View.VISIBLE
                        bubbleBtn.visibility = View.VISIBLE
                        manualToggle.visibility = View.VISIBLE
                    }
                }
            }
        }

        retryBtn.setOnClickListener { startDiscovery() }

        if (savedUrl.isNotEmpty()) {
            splash.visibility = View.GONE
            wv.visibility = View.VISIBLE
            wv.loadUrl(savedUrl)
            // Quietly refresh PC IP in background in case router reassigned DHCP IP
            ioExecutor.execute {
                val fresh = discoverMondayOnLan()
                if (fresh != null && fresh != savedUrl) {
                    prefs.edit().putString("pc_url", fresh).apply()
                    runOnUiThread { wv.loadUrl(fresh) }
                }
            }
        } else {
            splash.visibility = View.VISIBLE
            wv.visibility = View.GONE
            startDiscovery()
        }
    }

    private fun discoverMondayOnLan(): String? {
        return try {
            val socket = DatagramSocket().apply {
                broadcast = true
                soTimeout = 1600
            }
            val msg = "MONDAY_DISCOVER".toByteArray(Charsets.UTF_8)
            socket.send(DatagramPacket(msg, msg.size, InetAddress.getByName("255.255.255.255"), 18766))
            val buf = ByteArray(512)
            val resp = DatagramPacket(buf, buf.size)
            socket.receive(resp)
            socket.close()
            val json = JSONObject(String(resp.data, 0, resp.length, Charsets.UTF_8))
            if (json.optString("app") == "MONDAY") {
                val port = json.optInt("port", 8765)
                "http://${resp.address.hostAddress}:$port"
            } else {
                null
            }
        } catch (_: Exception) {
            null
        }
    }

    private fun requestInitialPhonePermissions() {
        val toRequest = mutableListOf<String>()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            toRequest.add(Manifest.permission.RECORD_AUDIO)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            toRequest.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        if (toRequest.isNotEmpty()) {
            permLauncher.launch(toRequest.toTypedArray())
        }
    }

    override fun onBackPressed() {
        val wv = webView
        if (wv != null && wv.canGoBack()) {
            wv.goBack()
        } else {
            super.onBackPressed()
        }
    }

    override fun onDestroy() {
        ioExecutor.shutdownNow()
        super.onDestroy()
    }
}
