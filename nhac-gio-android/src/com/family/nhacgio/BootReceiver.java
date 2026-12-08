package com.family.nhacgio;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Mở máy, đổi giờ, đổi múi giờ, cập nhật app: đặt lại mọi lần nhắc. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        SpeakService.restoreLeftover(ctx);
        Scheduler.scheduleAll(ctx);
    }
}
