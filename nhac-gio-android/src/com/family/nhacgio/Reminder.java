package com.family.nhacgio;

import android.content.Context;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.util.Locale;

/** Một lần nhắc. daysMask: bit 0 = thứ Hai ... bit 6 = Chủ nhật. */
public class Reminder {
    public static final String TTS = "tts";
    public static final String VOICE = "voice";
    public static final int WEEKDAYS = 31;
    public static final int ALL_DAYS = 127;

    private static final String[] SHORT_DAYS =
            {"T2", "T3", "T4", "T5", "T6", "T7", "CN"};

    public int id;
    public int hour = 7;
    public int minute = 0;
    public String text = "";
    public boolean enabled = true;
    public int daysMask = WEEKDAYS;
    public String source = TTS;
    public static final int MAX_REPEAT = 10;
    public int repeatCount = 2;
    public int gapSeconds = 10;

    public Reminder() {
    }

    public Reminder(int id, int hour, int minute, String text) {
        this.id = id;
        this.hour = hour;
        this.minute = minute;
        this.text = text;
    }

    public Reminder copy() {
        Reminder r = new Reminder(id, hour, minute, text);
        r.enabled = enabled;
        r.daysMask = daysMask;
        r.source = source;
        r.repeatCount = repeatCount;
        r.gapSeconds = gapSeconds;
        return r;
    }

    public boolean hasDay(int index) {
        return (daysMask & (1 << index)) != 0;
    }

    public boolean isVoice() {
        return VOICE.equals(source);
    }

    public String timeLabel() {
        return String.format(Locale.US, "%02d:%02d", hour, minute);
    }

    public String daysLabel() {
        if (daysMask == 0) {
            return "—";
        }
        if (daysMask == ALL_DAYS) {
            return "Mỗi ngày";
        }
        if (daysMask == WEEKDAYS) {
            return "T2 – T6";
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 7; i++) {
            if (hasDay(i)) {
                if (sb.length() > 0) {
                    sb.append(", ");
                }
                sb.append(SHORT_DAYS[i]);
            }
        }
        return sb.toString();
    }

    public static String shortDay(int index) {
        return SHORT_DAYS[index];
    }

    public static File recFile(Context ctx, int id) {
        return new File(ctx.getFilesDir(), "rec_" + id + ".m4a");
    }

    public static boolean hasRecording(Context ctx, int id) {
        File f = recFile(ctx, id);
        return f.isFile() && f.length() > 0;
    }

    public JSONObject toJson() throws JSONException {
        JSONObject o = new JSONObject();
        o.put("id", id);
        o.put("hour", hour);
        o.put("minute", minute);
        o.put("text", text);
        o.put("enabled", enabled);
        o.put("daysMask", daysMask);
        o.put("source", source);
        o.put("repeatCount", repeatCount);
        o.put("gapSeconds", gapSeconds);
        return o;
    }

    public static Reminder fromJson(JSONObject o) {
        Reminder r = new Reminder();
        r.id = o.optInt("id");
        r.hour = o.optInt("hour", 7);
        r.minute = o.optInt("minute", 0);
        r.text = o.optString("text", "");
        r.enabled = o.optBoolean("enabled", true);
        r.daysMask = o.optInt("daysMask", WEEKDAYS);
        r.source = o.optString("source", TTS);
        r.repeatCount = Math.max(1, Math.min(MAX_REPEAT, o.optInt("repeatCount", 2)));
        r.gapSeconds = Math.max(1, Math.min(60, o.optInt("gapSeconds", 10)));
        return r;
    }
}
