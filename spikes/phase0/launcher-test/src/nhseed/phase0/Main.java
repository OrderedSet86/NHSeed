package nhseed.phase0;

import com.sun.net.httpserver.HttpServer;
import java.awt.Desktop;
import java.awt.GraphicsEnvironment;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Map;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.SwingUtilities;

/**
 * Test launcher for the phase 0 checks. Prism starts this class as the main class of a test instance. The class writes
 * the result of each step to {@code phase0-marker.txt} in the working folder, keeps a server on 127.0.0.1 open for
 * {@code phase0-seconds.txt} seconds (default 90), then exits.
 */
public final class Main {

    private static final String MARKER = "phase0-marker.txt";
    private static final int DEFAULT_SECONDS = 90;

    private Main() {}

    public static void main(String[] args) throws Exception {
        final File workDir = new File(".").getCanonicalFile();
        try (PrintWriter marker = new PrintWriter(
            new OutputStreamWriter(new FileOutputStream(new File(workDir, MARKER)), StandardCharsets.UTF_8), true)) {
            marker.println("started=" + System.currentTimeMillis());
            marker.println("java.version=" + System.getProperty("java.version"));
            marker.println("java.home=" + System.getProperty("java.home"));
            marker.println("os.name=" + System.getProperty("os.name"));
            marker.println("cwd=" + workDir);
            marker.println("args=" + Arrays.toString(args));
            for (Map.Entry<String, String> e : System.getenv().entrySet()) {
                if (e.getKey().startsWith("INST_") || e.getKey().equals("FLATPAK_ID")) {
                    marker.println("env." + e.getKey() + "=" + e.getValue());
                }
            }
            marker.println("child=" + startChild(workDir));
            final HttpServer server = startServer();
            final int port = server.getAddress().getPort();
            marker.println("port=" + port);
            if (new File(workDir, "phase0-browse.txt").isFile()) {
                marker.println("browse=" + browse("http://127.0.0.1:" + port + "/?token=phase0"));
            }
            marker.println("headless=" + GraphicsEnvironment.isHeadless());
            if (!GraphicsEnvironment.isHeadless()) {
                SwingUtilities.invokeAndWait(Main::openWindow);
                marker.println("window=opened");
            }
            Thread.sleep(readSeconds(workDir) * 1000L);
            server.stop(0);
            marker.println("finished=" + System.currentTimeMillis());
        }
        System.exit(0);
    }

    private static String startChild(File workDir) {
        final File instanceDir = workDir.getParentFile();
        final File winPython = new File(instanceDir, "python/pythonw.exe");
        final File childMarker = new File(workDir, "phase0-child.txt");
        final ProcessBuilder pb;
        if (winPython.isFile()) {
            pb = new ProcessBuilder(winPython.getPath(), "-c",
                "import sys; open(r'" + childMarker.getPath() + "', 'w').write(sys.version)");
        } else if (File.separatorChar == '\\') {
            pb = new ProcessBuilder("cmd.exe", "/c", "echo cmd ok > \"" + childMarker.getPath() + "\"");
        } else {
            pb = new ProcessBuilder("/bin/sh", "-c", "echo sh ok > '" + childMarker.getPath() + "'");
        }
        try {
            final int exit = pb.directory(workDir).start().waitFor();
            return pb.command().get(0) + " exit " + exit;
        } catch (IOException | InterruptedException e) {
            return pb.command().get(0) + " failed: " + e;
        }
    }

    private static HttpServer startServer() throws IOException {
        final HttpServer server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        server.createContext("/", exchange -> {
            final byte[] body = "phase0 ok".getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, body.length);
            try (OutputStream out = exchange.getResponseBody()) {
                out.write(body);
            }
        });
        server.start();
        return server;
    }

    private static String browse(String url) {
        if (!Desktop.isDesktopSupported() || !Desktop.getDesktop().isSupported(Desktop.Action.BROWSE)) {
            return "unsupported";
        }
        try {
            Desktop.getDesktop().browse(new URI(url));
            return "ok";
        } catch (Exception e) {
            return "failed: " + e;
        }
    }

    private static void openWindow() {
        final JFrame frame = new JFrame("GTNH Seed Search");
        frame.add(new JLabel("  Seed search is running in your browser. Close this window to stop.  "));
        frame.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
        frame.pack();
        frame.setLocationRelativeTo(null);
        frame.setVisible(true);
    }

    private static int readSeconds(File workDir) {
        final File f = new File(workDir, "phase0-seconds.txt");
        if (!f.isFile()) {
            return DEFAULT_SECONDS;
        }
        try {
            return Integer.parseInt(new String(java.nio.file.Files.readAllBytes(f.toPath()),
                StandardCharsets.UTF_8).trim());
        } catch (IOException | NumberFormatException e) {
            return DEFAULT_SECONDS;
        }
    }
}
