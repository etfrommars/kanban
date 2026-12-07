package com.example.kanban;

import android.app.ActivityManager;
import android.app.Notification;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.IBinder;
import android.util.Log;

/**
 * 看门狗服务：周期检查自己是否在前台，不在就把自己拉回来，实现「一直显示」。
 * 前台服务降低被系统回收的概率（Android 4.4）。
 *
 * 维护模式（A+C）：
 *  - 通知栏提供「暂停 5 分钟」按钮，暂停期间不强拉面板回前台（否则无法在系统
 *    WiFi 设置里输密码），只保留一条可点击「立即恢复」的通知提醒。
 *  - 暂停到点自动恢复；也可在通知上点「立即恢复」提前恢复。
 */
public class WatchdogService extends Service {

    private static final String TAG = "KanbanWatchdog";
    private static final long CHECK_INTERVAL = 3000L;      // 3 秒巡检
    private static final long PAUSE_MS = 5 * 60 * 1000L;   // 暂停 5 分钟
    private static final String ACTION_PAUSE = "com.example.kanban.WATCHDOG_PAUSE";
    private static final String ACTION_RESUME = "com.example.kanban.WATCHDOG_RESUME";

    private Handler handler;
    private Runnable checkRunnable;
    private volatile long pausedUntil = 0L;   // 暂停截止时间戳，0=未暂停

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        handler = new Handler();
        startForegroundCompat();
        checkRunnable = new Runnable() {
            @Override
            public void run() {
                try {
                    // 暂停到期自动恢复
                    if (pausedUntil != 0L && System.currentTimeMillis() >= pausedUntil) {
                        pausedUntil = 0L;
                        startForegroundCompat();   // 恢复通知（带「暂停」按钮）
                        Log.i(TAG, "pause expired, resumed");
                    }
                    ensureForeground();
                } catch (Throwable t) {
                    Log.w(TAG, "check failed: " + t);
                }
                handler.postDelayed(this, CHECK_INTERVAL);
            }
        };
        handler.postDelayed(checkRunnable, CHECK_INTERVAL);
        Log.i(TAG, "watchdog started");
    }

    @Override
    public void onDestroy() {
        if (handler != null && checkRunnable != null) {
            handler.removeCallbacks(checkRunnable);
        }
        super.onDestroy();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        // 处理通知按钮动作
        if (intent != null && ACTION_PAUSE.equals(intent.getAction())) {
            pauseFor(PAUSE_MS);
        } else if (intent != null && ACTION_RESUME.equals(intent.getAction())) {
            resumeNow();
        }
        // 被系统回收后重启时，继续运行
        return START_STICKY;
    }

    private void pauseFor(long ms) {
        pausedUntil = System.currentTimeMillis() + ms;
        startForegroundCompat();   // 刷新通知为「已暂停 + 立即恢复」
        Log.i(TAG, "paused for " + ms + " ms");
    }

    private void resumeNow() {
        pausedUntil = 0L;
        startForegroundCompat();
        ensureForeground();
        Log.i(TAG, "resumed");
    }

    private boolean isPaused() {
        return pausedUntil != 0L && System.currentTimeMillis() < pausedUntil;
    }

    private void ensureForeground() {
        if (isPaused()) {
            return; // 维护模式：不强拉面板回前台，只保留可点击恢复的通知
        }
        String top = getTopPackage();
        if (top != null && top.equals(getPackageName())) {
            return; // 已经在前台
        }
        Intent i = new Intent(this, MainActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT
                | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        try {
            startActivity(i);
            Log.i(TAG, "brought to front (top=" + top + ")");
        } catch (Throwable t) {
            Log.w(TAG, "start activity failed: " + t);
        }
    }

    @SuppressWarnings("deprecation")
    private String getTopPackage() {
        try {
            ActivityManager am = (ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
            ActivityManager.RunningTaskInfo task = am.getRunningTasks(1).get(0);
            return task.topActivity != null ? task.topActivity.getPackageName() : null;
        } catch (Throwable t) {
            return null;
        }
    }

    /**
     * 前台通知：
     *  - 运行中：标题「面板运行中」+「暂停 5 分钟」按钮
     *  - 已暂停：标题「面板已暂停」+「立即恢复」按钮（点击恢复）
     */
    @SuppressWarnings("deprecation")
    private void startForegroundCompat() {
        boolean paused = isPaused();
        Notification.Builder b = new Notification.Builder(this);
        if (paused) {
            b.setContentTitle("面板已暂停");
            b.setContentText("点击「立即恢复」返回常亮显示");
        } else {
            b.setContentTitle("面板运行中");
            b.setContentText("常亮显示已开启");
        }
        b.setSmallIcon(android.R.drawable.ic_menu_view);
        b.setOngoing(true);
        PendingIntent contentPi = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class), 0);
        b.setContentIntent(contentPi);

        // 操作按钮（Android 4.1+ 支持；旧系统自动忽略）
        try {
            if (paused) {
                b.addAction(android.R.drawable.ic_media_play, "立即恢复",
                        actionIntent(ACTION_RESUME, 1));
            } else {
                b.addAction(android.R.drawable.ic_media_pause, "暂停 5 分钟",
                        actionIntent(ACTION_PAUSE, 2));
            }
        } catch (Throwable t) {
            Log.w(TAG, "addAction failed: " + t);
        }

        Notification n;
        try {
            n = b.build();
        } catch (Throwable t) {
            n = b.getNotification();
        }
        try {
            startForeground(1, n);
        } catch (Throwable t) {
            Log.w(TAG, "startForeground failed: " + t);
        }
    }

    private PendingIntent actionIntent(String action, int requestCode) {
        Intent i = new Intent(this, WatchdogService.class);
        i.setAction(action);
        return PendingIntent.getService(this, requestCode, i, 0);
    }
}
