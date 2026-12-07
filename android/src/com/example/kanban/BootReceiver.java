package com.example.kanban;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.util.Log;

/** 开机自启：等待系统就绪后启动看门狗服务与面板。 */
public class BootReceiver extends BroadcastReceiver {

    private static final String TAG = "KanbanBoot";

    @Override
    public void onReceive(final Context context, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) {
            return;
        }
        Log.i(TAG, "boot completed, scheduling start");
        // 稍等系统就绪，避免过早启动被拒
        new Handler().postDelayed(new Runnable() {
            @Override
            public void run() {
                try {
                    context.startService(new Intent(context, WatchdogService.class));
                } catch (Throwable t) {
                    Log.w(TAG, "start service failed: " + t);
                }
                try {
                    Intent i = new Intent(context, MainActivity.class);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(i);
                } catch (Throwable t) {
                    Log.w(TAG, "start activity failed: " + t);
                }
            }
        }, 8000L);
    }
}
