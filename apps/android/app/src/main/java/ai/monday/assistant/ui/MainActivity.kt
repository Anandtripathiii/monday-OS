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

class MainActivity : AppCompatActivity() {
    private var webView: WebView? = null
    private var setupView: LinearLayout? = null
    private var pendingWebPerm: PermissionRequest? = null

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

        val setup = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(56, 96, 56, 56)
            setBackgroundColor(Color.parseColor("#0B0909"))
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        }
        val title = TextView(this).apply {
            text = "MONDAY on Android"
            textSize = 22f
            setTextColor(Color.WHITE)
        }
        val hint = TextView(this).apply {
            text = "Paste your PC Phone Link (Settings → Audio & Mobile Pairing → Pair Phone) or enter http://<PC-IP>:8765"
            textSize = 13.5f
            setTextColor(Color.parseColor("#B5AAAA"))
            setPadding(0, 16, 0, 28)
        }
        val urlInput = EditText(this).apply {
            setText(savedUrl)
            setHint("http://192.168.1.10:8765/?pair=123456")
            setTextColor(Color.WHITE)
            setHintTextColor(Color.parseColor("#776E6E"))
            setBackgroundColor(Color.parseColor("#181414"))
            setPadding(28, 24, 28, 24)
        }
        val connectBtn = Button(this).apply {
            text = "Connect to PC"
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.parseColor("#FF5A4F"))
            setOnClickListener {
                val raw = urlInput.text.toString().trim()
                if (raw.isNotEmpty()) {
                    val normalized = if (raw.startsWith("http://") || raw.startsWith("https://")) raw else "http://$raw"
                    val baseOnly = Uri.parse(normalized).let { "${it.scheme}://${it.encodedAuthority}" }
                    prefs.edit().putString("pc_url", baseOnly).apply()
                    setup.visibility = View.GONE
                    wv.visibility = View.VISIBLE
                    wv.loadUrl(normalized)
                }
            }
        }
        val bubbleBtn = Button(this).apply {
            text = "Enable Floating Quick Bubble"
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

        setup.addView(title)
        setup.addView(hint)
        setup.addView(urlInput)
        setup.addView(connectBtn)
        setup.addView(bubbleBtn)
        setupView = setup

        root.addView(setup)
        root.addView(wv)
        setContentView(root)

        requestInitialPhonePermissions()

        if (savedUrl.isNotEmpty()) {
            setup.visibility = View.GONE
            wv.visibility = View.VISIBLE
            wv.loadUrl(savedUrl)
        } else {
            setup.visibility = View.VISIBLE
            wv.visibility = View.GONE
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
}
