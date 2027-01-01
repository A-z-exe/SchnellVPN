package com.schnellvpn.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Calendar

class NewYearTest {

    @Test
    fun seasonCoversDec25ThroughJan31Only() {
        assertTrue(NewYear.isNewYearSeason(NewYear.calendarOf(2026, Calendar.DECEMBER, 25)))
        assertTrue(NewYear.isNewYearSeason(NewYear.calendarOf(2026, Calendar.DECEMBER, 31)))
        assertTrue(NewYear.isNewYearSeason(NewYear.calendarOf(2027, Calendar.JANUARY, 1)))
        assertTrue(NewYear.isNewYearSeason(NewYear.calendarOf(2027, Calendar.JANUARY, 7)))
        assertTrue(NewYear.isNewYearSeason(NewYear.calendarOf(2027, Calendar.JANUARY, 31)))
        assertFalse(NewYear.isNewYearSeason(NewYear.calendarOf(2026, Calendar.DECEMBER, 24)))
        assertFalse(NewYear.isNewYearSeason(NewYear.calendarOf(2027, Calendar.FEBRUARY, 1)))
        assertFalse(NewYear.isNewYearSeason(NewYear.calendarOf(2026, Calendar.JUNE, 15)))
    }

    @Test
    fun seasonKeyJoinsDecemberAndJanuary() {
        val dec = NewYear.calendarOf(2026, Calendar.DECEMBER, 30)
        val jan = NewYear.calendarOf(2027, Calendar.JANUARY, 3)
        assertEquals("ny-2026", NewYear.seasonKey(dec))
        assertEquals("ny-2026", NewYear.seasonKey(jan))
        assertEquals("ny-2027", NewYear.seasonKey(NewYear.calendarOf(2027, Calendar.DECEMBER, 31)))
    }

    @Test
    fun greetingShownOncePerSeason() {
        val decMs = NewYear.calendarOf(2026, Calendar.DECEMBER, 31).timeInMillis
        val janMs = NewYear.calendarOf(2027, Calendar.JANUARY, 2).timeInMillis
        val nextDecMs = NewYear.calendarOf(2027, Calendar.DECEMBER, 28).timeInMillis
        val summerMs = NewYear.calendarOf(2027, Calendar.JULY, 1).timeInMillis

        assertTrue(NewYear.shouldShowGreeting(decMs, null))
        assertFalse(NewYear.shouldShowGreeting(janMs, "ny-2026"))
        assertTrue(NewYear.shouldShowGreeting(nextDecMs, "ny-2026"))
        assertFalse(NewYear.shouldShowGreeting(summerMs, null))
    }
}
