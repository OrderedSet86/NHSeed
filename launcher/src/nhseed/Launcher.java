package nhseed;

import java.awt.BorderLayout;
import java.awt.Desktop;
import java.awt.FlowLayout;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.stream.Stream;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JPanel;
import javax.swing.JTextArea;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

/**
 * Prism starts this class as the main class of the seed search instance. The launcher starts the Python app of the
 * instance, and opens the address of the search page in the browser. The app stops when the launcher closes stdin.
 */
public final class Launcher {

    private static final String PAGE_PREFIX = "page: ";
    private static final boolean IS_WINDOWS = File.separatorChar == '\\';

    private final JFrame frame = new JFrame("GTNH Seed Search");
    private final JTextArea status = new JTextArea("Starting");
    private final JButton openButton = new JButton("Open page");
    private final Process app;
    private final Path logPath;

    private Launcher(Process app, Path logPath) {
        this.app = app;
        this.logPath = logPath;
    }

    public static void main(String[] args) throws IOException {
        // Prism starts the instance in the folder `minecraft` of the instance
        final Path instanceDir = Paths.get("").toAbsolutePath().getParent();
        final Path dataDir = findDataDir();
        Files.createDirectories(dataDir);
        final Path logPath = dataDir.resolve("app.log");
        final Launcher launcher = new Launcher(startApp(instanceDir, dataDir, logPath), logPath);
        SwingUtilities.invokeLater(launcher::showWindow);
        launcher.watchApp();
    }

    /** The data folder is outside the instance, so an update of the instance keeps the searches. */
    private static Path findDataDir() {
        // Windows limits a path to 260 characters, and a server has long paths below the data folder
        final String localAppData = System.getenv("LOCALAPPDATA");
        if (IS_WINDOWS && localAppData != null) return Paths.get(localAppData, "nhseed");
        // the sandbox of a flatpak Prism can write to XDG_DATA_HOME
        final String dataHome = System.getenv("XDG_DATA_HOME");
        if (dataHome != null && !dataHome.isEmpty()) return Paths.get(dataHome, "nhseed");
        return Paths.get(System.getProperty("user.home"), ".local", "share", "nhseed");
    }

    private static Process startApp(Path instanceDir, Path dataDir, Path logPath) throws IOException {
        final Path python = instanceDir.resolve(IS_WINDOWS ? "python/pythonw.exe" : "python/bin/python3");
        // a zip can lose the permission of the file
        if (!IS_WINDOWS && !python.toFile().setExecutable(true)) throw new IOException("could not make " + python + " executable");
        final Path appDir = instanceDir.resolve("app");
        final List<String> command = new ArrayList<>(Arrays.asList(
            python.toString(),
            appDir.resolve("start.py").toString(),
            "page",
            "--exit-on-stdin-eof",
            "--data-dir",
            dataDir.toString(),
            "--prism-dir",
            instanceDir.getParent().getParent().toString()));
        for (String mod : new String[] { "probe", "fix" }) {
            command.add("--" + mod + "-jar");
            command.add(findJar(appDir.resolve("jars"), mod.equals("probe") ? "worldgenprobe" : "gtnhdeterminism").toString());
        }
        return new ProcessBuilder(command).redirectError(logPath.toFile()).start();
    }

    private static Path findJar(Path jarsDir, String mod) throws IOException {
        try (Stream<Path> jars = Files.list(jarsDir)) {
            return jars.filter(jar -> jar.getFileName().toString().startsWith(mod))
                .findFirst()
                .orElseThrow(() -> new IOException("no " + mod + " jar in " + jarsDir));
        }
    }

    private void showWindow() {
        final JPanel panel = new JPanel(new BorderLayout(12, 12));
        panel.setBorder(BorderFactory.createEmptyBorder(16, 20, 12, 20));
        status.setEditable(false);
        status.setLineWrap(true);
        status.setWrapStyleWord(true);
        status.setOpaque(false);
        status.setFont(UIManager.getFont("Label.font"));
        panel.add(status, BorderLayout.CENTER);
        final JPanel buttons = new JPanel(new FlowLayout(FlowLayout.RIGHT, 8, 0));
        openButton.setEnabled(false);
        buttons.add(openButton);
        panel.add(buttons, BorderLayout.SOUTH);
        frame.setContentPane(panel);
        frame.setDefaultCloseOperation(JFrame.DO_NOTHING_ON_CLOSE);
        frame.addWindowListener(new WindowAdapter() {

            @Override
            public void windowClosing(WindowEvent event) {
                showStatus("Stopping");
                new Thread(Launcher.this::stopApp).start();
            }
        });
        frame.setSize(460, 180);
        frame.setLocationRelativeTo(null);
        frame.setVisible(true);
    }

    private void showStatus(String text) {
        SwingUtilities.invokeLater(() -> status.setText(text));
    }

    /** Read the output of the app until the app stops. */
    private void watchApp() throws IOException {
        try (BufferedReader output = new BufferedReader(
            new InputStreamReader(app.getInputStream(), StandardCharsets.UTF_8))) {
            for (String line = output.readLine(); line != null; line = output.readLine()) {
                if (line.startsWith(PAGE_PREFIX)) showPage(line.substring(PAGE_PREFIX.length()));
            }
        }
        showStatus("The app stopped. The reason is in " + logPath);
        SwingUtilities.invokeLater(() -> openButton.setEnabled(false));
    }

    private void showPage(String url) {
        showStatus("Seed search is open in your browser. Close this window to stop.");
        SwingUtilities.invokeLater(() -> {
            openButton.addActionListener(event -> openPage(url));
            openButton.setEnabled(true);
        });
        openPage(url);
    }

    private void openPage(String url) {
        try {
            if (IS_WINDOWS) {
                Desktop.getDesktop().browse(URI.create(url));
            } else {
                // Desktop.browse() doesn't open a browser from the sandbox of a flatpak
                new ProcessBuilder("xdg-open", url).start();
            }
        } catch (IOException exception) {
            showStatus("Open " + url);
        }
    }

    private void stopApp() {
        try {
            app.getOutputStream().close();
            app.waitFor();
        } catch (IOException | InterruptedException exception) {
            app.destroy();
        }
        System.exit(0);
    }
}
