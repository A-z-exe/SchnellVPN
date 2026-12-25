package com.schnellvpn.app

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.DataInputStream
import java.io.IOException
import java.net.InetAddress
import java.net.ServerSocket
import java.net.SocketTimeoutException
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread

class TunnelProbeTest {

    @Test
    fun encodesDomainTargetWithAtyp3() {
        val request = TunnelProbe.encodeSocks5ConnectRequest("www.gstatic.com", 443)
        val expected = byteArrayOf(0x05, 0x01, 0x00, 0x03, 15) +
            "www.gstatic.com".toByteArray(Charsets.UTF_8) +
            byteArrayOf(0x01, 0xBB.toByte())
        assertArrayEquals(expected, request)
    }

    @Test
    fun encodesIpv4TargetWithAtyp1() {
        val request = TunnelProbe.encodeSocks5ConnectRequest("1.1.1.1", 443)
        val expected = byteArrayOf(
            0x05, 0x01, 0x00, 0x01,
            1, 1, 1, 1,
            0x01, 0xBB.toByte()
        )
        assertArrayEquals(expected, request)
    }

    @Test
    fun parsesHttpStatusLine() {
        assertEquals(204, TunnelProbe.parseHttpStatusCode("HTTP/1.1 204 No Content"))
        assertEquals(200, TunnelProbe.parseHttpStatusCode("HTTP/1.0 200 OK"))
        assertEquals(302, TunnelProbe.parseHttpStatusCode("HTTP/1.1 302 Found"))
        assertNull(TunnelProbe.parseHttpStatusCode(""))
        assertNull(TunnelProbe.parseHttpStatusCode("garbage"))
        assertNull(TunnelProbe.parseHttpStatusCode("HTTP/1.1 abc"))
    }

    @Test
    fun socks5ConnectPerformsHandshakeAndTunnelsData() {
        val server = ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))
        val seenRequest = AtomicReference<ByteArray>()
        val worker = thread(start = true, name = "fake-socks5") {
            server.accept().use { client ->
                client.soTimeout = 3000
                val input = DataInputStream(client.getInputStream())
                val out = client.getOutputStream()

                val greeting = ByteArray(3)
                input.readFully(greeting)
                assertArrayEquals(byteArrayOf(0x05, 0x01, 0x00), greeting)
                out.write(byteArrayOf(0x05, 0x00))
                out.flush()

                val head = ByteArray(4)
                input.readFully(head)
                assertEquals(0x05, head[0].toInt())
                assertEquals(0x01, head[1].toInt())
                assertEquals(0x03, head[3].toInt())
                val hostLen = input.readUnsignedByte()
                val host = ByteArray(hostLen)
                input.readFully(host)
                val port = input.readUnsignedShort()
                val full = head + byteArrayOf(hostLen.toByte()) + host +
                    byteArrayOf((port shr 8).toByte(), port.toByte())
                seenRequest.set(full)

                out.write(byteArrayOf(0x05, 0x00, 0x00, 0x01, 127, 0, 0, 1, 0x1F, 0x90.toByte()))
                out.flush()

                val b = input.read()
                if (b >= 0) {
                    out.write(b)
                    out.flush()
                }
            }
        }

        try {
            TunnelProbe.socks5Connect(server.localPort, "example.com", 443, 2000).use { socket ->
                socket.soTimeout = 2000
                socket.getOutputStream().write(42)
                socket.getOutputStream().flush()
                assertEquals(42, socket.getInputStream().read())
            }
            worker.join(3000)
            val request = seenRequest.get()
            assertTrue(request != null && request.isNotEmpty())
            assertEquals(0x03, request!![3].toInt())
            assertArrayEquals(
                TunnelProbe.encodeSocks5ConnectRequest("example.com", 443),
                request
            )
        } finally {
            try { server.close() } catch (_: Exception) { }
            worker.join(1000)
        }
    }

    @Test
    fun socks5ConnectFailsWhenProxyRejectsConnect() {
        val server = ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))
        val worker = thread(start = true, name = "fake-socks5-reject") {
            server.accept().use { client ->
                client.soTimeout = 3000
                val input = DataInputStream(client.getInputStream())
                val out = client.getOutputStream()
                val greeting = ByteArray(3)
                input.readFully(greeting)
                out.write(byteArrayOf(0x05, 0x00))
                out.flush()
                val head = ByteArray(4)
                input.readFully(head)
                if (head[3].toInt() == 0x03) {
                    val len = input.readUnsignedByte()
                    input.readFully(ByteArray(len))
                } else {
                    input.readFully(ByteArray(4))
                }
                input.readFully(ByteArray(2))
                out.write(byteArrayOf(0x05, 0x05, 0x00, 0x01, 0, 0, 0, 0, 0, 0))
                out.flush()
            }
        }
        try {
            assertThrows(IOException::class.java) {
                TunnelProbe.socks5Connect(server.localPort, "example.com", 443, 2000).close()
            }
        } finally {
            try { server.close() } catch (_: Exception) { }
            worker.join(2000)
        }
    }

    @Test
    fun socks5ConnectTimesOutOnSilentProxy() {
        val server = ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))
        val worker = thread(start = true, name = "fake-socks5-silent") {
            try {
                server.accept().use { client ->
                    Thread.sleep(1500)
                }
            } catch (_: Exception) { }
        }
        try {
            val error = assertThrows(IOException::class.java) {
                TunnelProbe.socks5Connect(server.localPort, "example.com", 443, 250).close()
            }
            assertTrue(error is SocketTimeoutException || error.cause is SocketTimeoutException)
        } finally {
            try { server.close() } catch (_: Exception) { }
            worker.join(2000)
        }
    }
}
