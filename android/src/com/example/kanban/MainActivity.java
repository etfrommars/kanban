package com.example.kanban;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Vibrator;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

public class MainActivity extends Activity {

    // 面板页（PC 后端地址）  —— 排障时可临时加 ?tpdebug=1 显示触摸板诊断层
    private static final String URL_DASH = "http://66.66.66.114:8080/dashboard";
    private static final String FALLBACK = "file:///android_asset/offline.html";

    private WebView wv;
    private boolean showingFallback = false;
    private final Handler uiHandler = new Handler();

    /** JS 通过 window.kanban.buzz(ms) 调用：走原生 Vibrator，比 navigator.vibrate 可靠 */
    @JavascriptInterface
    public void buzz(long ms) {
        try {
            Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
            if (v != null && v.hasVibrator()) {
                v.vibrate(ms > 0 ? ms : 30L);
            }
        } catch (Throwable t) { }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // 常亮：屏幕不熄灭
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        applyImmersive();

        wv = new WebView(this);
        wv.setBackgroundColor(Color.BLACK); // 加载期间/失败时不闪白屏
        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(true);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        // 资源走缓存，弱网也能出画面
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        wv.setInitialScale(1);
        // 暴露原生震动给 JS：window.kanban.buzz(ms)
        wv.addJavascriptInterface(new JsBridge(), "kanban");
        wv.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView view, int errorCode,
                                        String description, String failingUrl) {
                // 网络不可用/后端没开：显示本地兜底页（页面会自动重试真正的面板地址）
                if (!showingFallback && failingUrl != null && failingUrl.startsWith("http")) {
                    showingFallback = true;
                    view.loadUrl(FALLBACK);
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                if (url != null && url.startsWith("http")) {
                    showingFallback = false;
                }
            }
        });
        setContentView(wv);

        wv.loadUrl(URL_DASH);

        // 主动巡检：某些旧 WebView 加载失败不回调 onReceivedError（停在白屏）。
        // 这里周期检查当前 URL，若既不在面板也不在兜底页，则强制切到兜底页。
        uiHandler.postDelayed(new Runnable() {
            @Override
            public void run() {
                if (wv != null && !showingFallback) {
                    String u = wv.getUrl();
                    if (u == null || (!u.startsWith("http") && !u.startsWith(FALLBACK))) {
                        showingFallback = true;
                        wv.loadUrl(FALLBACK);
                    }
                }
                uiHandler.postDelayed(this, 5000L);
            }
        }, 5000L);

        // 启动看门狗服务（保持常驻）
        try {
            startService(new Intent(this, WatchdogService.class));
        } catch (Throwable t) { }
    }

    private void applyImmersive() {
        final View decor = getWindow().getDecorView();
        decor.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            applyImmersive();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        applyImmersive();
        // 回到前台时，若停在兜底页则重试真实面板
        if (wv != null && showingFallback) {
            showingFallback = false;
            wv.loadUrl(URL_DASH);
        }
        try {
            startService(new Intent(this, WatchdogService.class));
        } catch (Throwable t) { }
    }

    /** 返回键只退到后台，不退出；看门狗会自动拉回前台，实现「一直显示」。 */
    @Override
    public void onBackPressed() {
        Intent i = new Intent(Intent.ACTION_MAIN);
        i.addCategory(Intent.CATEGORY_HOME);
        i.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(i);
    }

    /** JS 桥：window.kanban.buzz() → 原生震动。无参/0=默认双震；传 ms=单次震动指定时长 */
    private class JsBridge {
        @JavascriptInterface
        public void buzz(long ms) {
            try {
                Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
                if (v == null || !v.hasVibrator()) return;
                if (ms > 0) {
                    v.vibrate(ms);
                    return;
                }
                // 默认：双震（震90 停60 震90），比单次更明显
                long[] pattern = {0, 90, 60, 90};
                v.vibrate(pattern, -1);
            } catch (Throwable t) { }
        }
    }
}
