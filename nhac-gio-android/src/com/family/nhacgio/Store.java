package com.family.nhacgio;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;

/** Lưu danh sách lần nhắc (JSON) và cài đặt chung trong SharedPreferences. */
public final class Store {
    private static final String PREFS = "nhacgio";
    private static final String KEY_LIST = "reminders";
    private static final String KEY_NEXT_ID = "next_id";
    private static final String KEY_VOLUME = "volume_percent";
    private static final String KEY_ASKED_NOTIF = "asked_notif";
    private static final String KEY_VOL_PENDING = "vol_pending";

    private Store() {
    }

    private static SharedPreferences prefs(Context ctx) {
        return ctx.getApplicationContext()
                .getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    public static synchronized List<Reminder> load(Context ctx) {
        SharedPreferences p = prefs(ctx);
        if (!p.contains(KEY_LIST)) {
            List<Reminder> seed = defaults();
            write(p, seed);
            p.edit().putInt(KEY_NEXT_ID, seed.size() + 1).apply();
            return seed;
        }
        List<Reminder> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(p.getString(KEY_LIST, "[]"));
            for (int i = 0; i < a.length(); i++) {
                out.add(Reminder.fromJson(a.getJSONObject(i)));
            }
        } catch (JSONException e) {
            // dữ liệu hỏng: trả danh sách đã đọc được
        }
        if (migrateOldDefaults(out)) {
            write(p, out);
        }
        Collections.sort(out, new Comparator<Reminder>() {
            @Override
            public int compare(Reminder x, Reminder y) {
                int tx = x.hour * 60 + x.minute;
                int ty = y.hour * 60 + y.minute;
                return tx != ty ? tx - ty : x.id - y.id;
            }
        });
        return out;
    }

    private static void write(SharedPreferences p, List<Reminder> list) {
        JSONArray a = new JSONArray();
        try {
            for (Reminder r : list) {
                a.put(r.toJson());
            }
        } catch (JSONException e) {
            return;
        }
        p.edit().putString(KEY_LIST, a.toString()).apply();
    }

    public static synchronized Reminder get(Context ctx, int id) {
        for (Reminder r : load(ctx)) {
            if (r.id == id) {
                return r;
            }
        }
        return null;
    }

    public static synchronized void put(Context ctx, Reminder r) {
        List<Reminder> list = load(ctx);
        boolean found = false;
        for (int i = 0; i < list.size(); i++) {
            if (list.get(i).id == r.id) {
                list.set(i, r);
                found = true;
            }
        }
        if (!found) {
            list.add(r);
        }
        write(prefs(ctx), list);
    }

    public static synchronized void delete(Context ctx, int id) {
        List<Reminder> list = load(ctx);
        for (int i = list.size() - 1; i >= 0; i--) {
            if (list.get(i).id == id) {
                list.remove(i);
            }
        }
        write(prefs(ctx), list);
        Reminder.recFile(ctx, id).delete();
    }

    public static synchronized int newId(Context ctx) {
        SharedPreferences p = prefs(ctx);
        int next = p.getInt(KEY_NEXT_ID, 1);
        for (Reminder r : load(ctx)) {
            next = Math.max(next, r.id + 1);
        }
        p.edit().putInt(KEY_NEXT_ID, next + 1).apply();
        return next;
    }

    public static int volume(Context ctx) {
        return prefs(ctx).getInt(KEY_VOLUME, 80);
    }

    public static void setVolume(Context ctx, int percent) {
        prefs(ctx).edit().putInt(KEY_VOLUME, percent).apply();
    }

    public static boolean askedNotif(Context ctx) {
        return prefs(ctx).getBoolean(KEY_ASKED_NOTIF, false);
    }

    public static void setAskedNotif(Context ctx) {
        prefs(ctx).edit().putBoolean(KEY_ASKED_NOTIF, true).apply();
    }

    /** Âm lượng báo thức gốc, còn nhớ lại nếu lần đọc trước bị tắt giữa chừng. */
    public static int pendingVolume(Context ctx) {
        return prefs(ctx).getInt(KEY_VOL_PENDING, -1);
    }

    public static void setPendingVolume(Context ctx, int vol) {
        SharedPreferences.Editor e = prefs(ctx).edit();
        if (vol < 0) {
            e.remove(KEY_VOL_PENDING);
        } else {
            e.putInt(KEY_VOL_PENDING, vol);
        }
        e.apply();
    }

    private static List<Reminder> defaults() {
        List<Reminder> l = new ArrayList<>();
        // Giờ được đọc tự động trước câu nhắc, nên câu nhắc không nhắc lại giờ.
        l.add(new Reminder(1, 7, 0, NEW_TEXT[0]));
        l.add(new Reminder(2, 7, 8, NEW_TEXT[1]));
        l.add(new Reminder(3, 7, 15, NEW_TEXT[2]));
        l.add(new Reminder(4, 7, 22, NEW_TEXT[3]));
        l.add(new Reminder(5, 7, 26, NEW_TEXT[4]));
        l.add(new Reminder(6, 7, 30, NEW_TEXT[5]));
        l.get(0).repeatCount = 3;
        return l;
    }

    // Câu mặc định bản 1.0 (có đọc giờ trong câu) -> câu mới không có giờ.
    private static final String[] OLD_TEXT = {
            "Bảy giờ rồi con ơi. Con dậy đánh răng rửa mặt nhé.",
            "Bảy giờ tám phút rồi. Con thay quần áo đi.",
            "Bảy giờ mười lăm rồi. Con ra ăn sáng nhé.",
            "Bảy giờ hai mươi hai rồi. Con ăn nhanh lên nhé.",
            "Bảy giờ hai mươi sáu rồi. Con đi giày, đeo cặp.",
            "Bảy giờ rưỡi rồi. Đi học thôi con."
    };
    private static final String[] NEW_TEXT = {
            "Con dậy đánh răng rửa mặt nhé.",
            "Con thay quần áo đi.",
            "Con ra ăn sáng nhé.",
            "Con ăn nhanh lên nhé.",
            "Con đi giày, đeo cặp.",
            "Đi học thôi con."
    };

    /** Đổi câu mặc định cũ (còn giờ trong câu) để không đọc giờ hai lần. */
    private static boolean migrateOldDefaults(List<Reminder> list) {
        boolean changed = false;
        for (Reminder r : list) {
            for (int i = 0; i < OLD_TEXT.length; i++) {
                if (OLD_TEXT[i].equals(r.text)) {
                    r.text = NEW_TEXT[i];
                    changed = true;
                }
            }
        }
        return changed;
    }
}
