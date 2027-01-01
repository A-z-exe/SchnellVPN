package com.schnellvpn.app

import java.util.Calendar
import java.util.TimeZone

/**
 * Gregorian New Year helpers: the in-app snowfall and greeting run from
 * December 25 through January 31 inclusive and appear once per season.
 * Pure JVM so it can be unit-tested without Android classes.
 */
object NewYear {

    fun isNewYearSeason(now: Calendar): Boolean {
        val month = now.get(Calendar.MONTH)
        val day = now.get(Calendar.DAY_OF_MONTH)
        return (month == Calendar.DECEMBER && day >= 25) ||
            (month == Calendar.JANUARY && day <= 31)
    }

    /** Stable id for the season, e.g. "ny-2026" covers Dec 2026 and Jan 2027. */
    fun seasonKey(now: Calendar): String {
        val year = now.get(Calendar.YEAR)
        val seasonYear = if (now.get(Calendar.MONTH) == Calendar.JANUARY) year - 1 else year
        return "ny-$seasonYear"
    }

    fun isNewYearSeason(nowMs: Long = System.currentTimeMillis()): Boolean {
        val cal = Calendar.getInstance().apply { timeInMillis = nowMs }
        return isNewYearSeason(cal)
    }

    fun seasonKey(nowMs: Long = System.currentTimeMillis()): String {
        val cal = Calendar.getInstance().apply { timeInMillis = nowMs }
        return seasonKey(cal)
    }

    /** True when the greeting should be shown for [nowMs] given the last seen season key. */
    fun shouldShowGreeting(nowMs: Long, lastSeenSeason: String?): Boolean {
        val cal = Calendar.getInstance().apply { timeInMillis = nowMs }
        if (!isNewYearSeason(cal)) return false
        return seasonKey(cal) != lastSeenSeason
    }

    /** Convenience for tests: a calendar for the given Gregorian date in [tz]. */
    internal fun calendarOf(
        year: Int,
        month: Int,
        day: Int,
        tz: TimeZone = TimeZone.getTimeZone("UTC")
    ): Calendar = Calendar.getInstance(tz).apply {
        clear()
        set(year, month, day, 12, 0, 0)
    }
}
