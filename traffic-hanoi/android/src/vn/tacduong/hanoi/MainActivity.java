package vn.tacduong.hanoi;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/**
 * Vỏ WebView mở web/index.html trong assets. Dữ liệu (bộ phố, kết quả quét, key) nằm trong localStorage.
 * fetch() https tới TomTom từ trang file:// chạy được vì TomTom trả CORS cho Origin null.
 */
public class MainActivity extends Activity {
    private WebView web;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#F4F5F7"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);       // localStorage
        s.setAllowFileAccess(true);         // file:///android_asset
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setTextZoom(100);
        web.setWebViewClient(new WebViewClient());
        web.setWebChromeClient(new WebChromeClient());   // để alert/prompt/confirm hiện được
        setContentView(web);
        if (state != null) web.restoreState(state);
        else web.loadUrl("file:///android_asset/web/index.html");
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    /** Back: đóng hộp thoại / về danh sách (window.TH_androidBack); ở danh sách thì thoát. */
    @Override
    public void onBackPressed() {
        web.evaluateJavascript(
            "(function(){try{return !!(window.TH_androidBack&&window.TH_androidBack());}catch(e){return false;}})()",
            new ValueCallback<String>() {
                @Override public void onReceiveValue(String v) {
                    if (!"true".equals(v)) MainActivity.super.onBackPressed();
                }
            });
    }

    @Override protected void onPause() { web.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); web.onResume(); }
    @Override protected void onDestroy() { web.destroy(); super.onDestroy(); }
}
