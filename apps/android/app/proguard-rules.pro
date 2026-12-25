# Keep WebView and JS bridge classes minimal
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}
