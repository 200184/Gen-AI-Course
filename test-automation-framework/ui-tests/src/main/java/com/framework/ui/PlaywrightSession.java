package com.framework.ui;

import com.framework.core.config.FrameworkConfig;
import com.microsoft.playwright.Browser;
import com.microsoft.playwright.BrowserContext;
import com.microsoft.playwright.BrowserType;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.Playwright;
import com.microsoft.playwright.Tracing;

import java.nio.file.Path;
import java.nio.file.Paths;

/**
 * Owns one Playwright instance, browser, context and page for a single test.
 * Browser type, headless mode, timeouts and binary path come from framework config.
 */
public final class PlaywrightSession implements AutoCloseable {

    private final Playwright playwright;
    private final Browser browser;
    private final BrowserContext context;
    private final Page page;

    private PlaywrightSession(Playwright playwright, Browser browser, BrowserContext context, Page page) {
        this.playwright = playwright;
        this.browser = browser;
        this.context = context;
        this.page = page;
    }

    public static PlaywrightSession start() {
        Playwright playwright = Playwright.create();
        Browser browser = launch(playwright);
        BrowserContext context = browser.newContext(new Browser.NewContextOptions()
                .setViewportSize(1280, 800)
                .setIgnoreHTTPSErrors(true));
        int timeout = FrameworkConfig.getInt("ui.timeoutMs", 10_000);
        context.setDefaultTimeout(timeout);
        context.setDefaultNavigationTimeout(timeout);
        context.tracing().start(new Tracing.StartOptions().setScreenshots(true).setSnapshots(true));
        Page page = context.newPage();
        return new PlaywrightSession(playwright, browser, context, page);
    }

    private static Browser launch(Playwright playwright) {
        BrowserType.LaunchOptions options = new BrowserType.LaunchOptions()
                .setHeadless(FrameworkConfig.getBoolean("ui.headless", true))
                .setSlowMo(FrameworkConfig.getDouble("ui.slowMoMs", 0));
        String executable = FrameworkConfig.get("ui.browser.executablePath", "");
        if (!executable.isEmpty()) {
            options.setExecutablePath(Paths.get(executable));
        }
        return switch (FrameworkConfig.get("ui.browser", "chromium").toLowerCase()) {
            case "firefox" -> playwright.firefox().launch(options);
            case "webkit" -> playwright.webkit().launch(options);
            default -> playwright.chromium().launch(options);
        };
    }

    public Page page() {
        return page;
    }

    /** Saves the trace to target/traces/<name>.zip. Call before close(). */
    public Path saveTrace(String name) {
        Path path = Paths.get("target", "traces", name + ".zip");
        context.tracing().stop(new Tracing.StopOptions().setPath(path));
        return path;
    }

    /** Stops tracing without saving, used when a test passed. */
    public void discardTrace() {
        context.tracing().stop();
    }

    @Override
    public void close() {
        try {
            context.close();
        } finally {
            try {
                browser.close();
            } finally {
                playwright.close();
            }
        }
    }
}
