package com.family.nhacgio;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.PowerManager;

/** Nhận báo thức đến giờ: bật dịch vụ đọc, rồi đặt lại lần nhắc kế tiếp. */
public class AlarmReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        try {
            int id = intent.getIntExtra(Scheduler.EXTRA_ID, -1);
            Reminder r = Store.get(ctx, id);
            if (r != null && r.enabled) {
                // giữ máy thức tới khi dịch vụ đọc tự giữ khoá thức (tự nhả sau 30 giây)
                PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
                pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "nhacgio:fire").acquire(30_000L);
                SpeakService.start(ctx, r);
            }
        } catch (RuntimeException e) {
            // vẫn đặt lại các lần nhắc bên dưới
        } finally {
            Scheduler.scheduleAll(ctx);
        }
    }
}
