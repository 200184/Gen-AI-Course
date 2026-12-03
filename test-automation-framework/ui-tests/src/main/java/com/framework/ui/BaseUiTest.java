package com.framework.ui;

import com.framework.core.app.AppUnderTest;
import com.microsoft.playwright.Page;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.extension.ExtendWith;

/**
 * Base class for UI tests. Each test gets a fresh browser context and page.
 * On failure, a screenshot and a Playwright trace are written to target/.
 */
@ExtendWith(ScreenshotOnFailureExtension.class)
public abstract class BaseUiTest {

    private PlaywrightSession session;
    private boolean failed;

    @BeforeEach
    void openBrowser() {
        session = PlaywrightSession.start();
    }

    @AfterEach
    void closeBrowser() {
        if (session == null) {
            return;
        }
        if (!failed) {
            session.discardTrace();
        }
        session.close();
        session = null;
    }

    protected Page page() {
        return session.page();
    }

    /** Opens a path on the system under test, e.g. open("/login"). */
    protected void open(String path) {
        page().navigate(AppUnderTest.baseUrl() + path);
    }

    PlaywrightSession session() {
        return session;
    }

    void markFailed() {
        failed = true;
    }
}
