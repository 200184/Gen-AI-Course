package com.framework.core.app;

import com.framework.core.config.FrameworkConfig;

/**
 * Resolves the base URL of the system under test for every module.
 * If app.baseUrl is set, that environment is used. Otherwise the bundled
 * demo app is started once per JVM on a free local port.
 */
public final class AppUnderTest {

    private static String embeddedBaseUrl;

    private AppUnderTest() {
    }

    public static synchronized String baseUrl() {
        String configured = FrameworkConfig.get("app.baseUrl", "");
        if (!configured.isEmpty()) {
            return stripTrailingSlash(configured);
        }
        if (embeddedBaseUrl == null) {
            embeddedBaseUrl = new DemoAppServer().start();
        }
        return embeddedBaseUrl;
    }

    public static boolean isEmbedded() {
        return FrameworkConfig.get("app.baseUrl", "").isEmpty();
    }

    private static String stripTrailingSlash(String url) {
        return url.endsWith("/") ? url.substring(0, url.length() - 1) : url;
    }
}
