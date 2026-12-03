package com.framework.ui;

import com.framework.core.config.FrameworkConfig;
import com.microsoft.playwright.Page;
import org.junit.jupiter.api.extension.ExtensionContext;
import org.junit.jupiter.api.extension.TestExecutionExceptionHandler;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;

/**
 * Runs while the test body is failing, before @AfterEach. Saves a full-page
 * screenshot and a Playwright trace, then rethrows so JUnit still reports the failure.
 */
public class ScreenshotOnFailureExtension implements TestExecutionExceptionHandler {

    @Override
    public void handleTestExecutionException(ExtensionContext context, Throwable throwable) throws Throwable {
        Object instance = context.getRequiredTestInstance();
        if (instance instanceof BaseUiTest test) {
            test.markFailed();
        }
        if (instance instanceof BaseUiTest test && test.session() != null) {
            String name = safeName(context.getDisplayName());
            try {
                Page page = test.session().page();
                Path dir = Paths.get(FrameworkConfig.get("ui.screenshotsDir", "target/screenshots"));
                Files.createDirectories(dir);
                Path shot = dir.resolve(name + ".png");
                page.screenshot(new Page.ScreenshotOptions().setPath(shot).setFullPage(true));
                Path trace = test.session().saveTrace(name);
                System.out.println("UI failure artifacts: " + shot + " , " + trace);
            } catch (RuntimeException e) {
                System.err.println("Could not save UI failure artifacts: " + e.getMessage());
            }
        }
        throw throwable;
    }

    private static String safeName(String displayName) {
        return displayName.replaceAll("[^A-Za-z0-9._-]+", "_");
    }
}
