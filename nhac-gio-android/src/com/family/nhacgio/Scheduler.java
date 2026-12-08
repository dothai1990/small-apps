package com.family.nhacgio;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;

import java.util.Calendar;

/** Đặt báo thức hệ thống cho lần nhắc kế tiếp của từng câu nhắc. */
public final class Scheduler {
    public static final String ACTION_FIRE = "com.family.nhacgio.FIRE";
    public static final String EXTRA_ID = "id";

    private Scheduler() {
    }

    /** Thời điểm tới của một lần nhắc (ms), hoặc -1 nếu không có ngày nào. */
    public static long nextTime(Reminder r, long now) {
        if (r.daysMask == 0) {
            return -1;
        }
        for (int d = 0; d <= 7; d++) {
            Calendar c = Calendar.getInstance();
            c.setTimeInMillis(now);
            c.add(Calendar.DAY_OF_YEAR, d);
            c.set(Calendar.HOUR_OF_DAY, r.hour);
            c.set(Calendar.MINUTE, r.minute);
            c.set(Calendar.SECOND, 0);
            c.set(Calendar.MILLISECOND, 0);
            int dow = c.get(Calendar.DAY_OF_WEEK);
            int index = (dow + 5) % 7; // thứ Hai = 0 ... Chủ nhật = 6
            if (c.getTimeInMillis() > now && r.hasDay(index)) {
                return c.getTimeInMillis();
            }
        }
        return -1;
    }

    /** Thời điểm sớm nhất trong các lần nhắc đang bật, hoặc -1. */
    public static long nextOverall(Context ctx) {
        long now = System.currentTimeMillis();
        long best = -1;
        for (Reminder r : Store.load(ctx)) {
            if (!r.enabled) {
                continue;
            }
            long t = nextTime(r, now);
            if (t > 0 && (best < 0 || t < best)) {
                best = t;
            }
        }
        return best;
    }

    private static PendingIntent firePending(Context ctx, int id, int flags) {
        Intent i = new Intent(ctx, AlarmReceiver.class);
        i.setAction(ACTION_FIRE);
        i.putExtra(EXTRA_ID, id);
        return PendingIntent.getBroadcast(
                ctx, id, i, flags | PendingIntent.FLAG_IMMUTABLE);
    }

    public static void cancel(Context ctx, int id) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        PendingIntent pi = firePending(ctx, id, PendingIntent.FLAG_NO_CREATE);
        if (pi != null) {
            am.cancel(pi);
            pi.cancel();
        }
    }

    public static void scheduleAll(Context ctx) {
        Context app = ctx.getApplicationContext();
        AlarmManager am = (AlarmManager) app.getSystemService(Context.ALARM_SERVICE);
        long now = System.currentTimeMillis();
        Intent show = new Intent(app, MainActivity.class);
        PendingIntent showPi = PendingIntent.getActivity(
                app, 0, show, PendingIntent.FLAG_IMMUTABLE);
        for (Reminder r : Store.load(app)) {
            long t = r.enabled ? nextTime(r, now) : -1;
            if (t < 0) {
                cancel(app, r.id);
                continue;
            }
            PendingIntent pi = firePending(app, r.id, PendingIntent.FLAG_UPDATE_CURRENT);
            try {
                am.setAlarmClock(new AlarmManager.AlarmClockInfo(t, showPi), pi);
            } catch (SecurityException e) {
                // không có quyền báo thức chính xác: bỏ qua lần nhắc này
            }
        }
    }
}
