package com.framework.core.config;

import java.io.IOException;
import java.io.InputStream;
import java.util.Locale;
import java.util.Properties;

/**
 * Single place to read configuration for every module.
 *
 * Resolution order (first match wins):
 *   1. JVM system property   (-Dkey=value)
 *   2. Environment variable  (key upper-cased, dots become underscores: app.baseUrl -> APP_BASEURL)
 *   3. Environment file      (-Denv=qa loads framework-qa.properties from the classpath)
 *   4. framework.properties  (classpath defaults)
 */
public final class FrameworkConfig {

    private static final Properties DEFAULTS = load("framework.properties");
    private static final Properties ENV_FILE = loadEnvironmentFile();

    private FrameworkConfig() {
    }

    public static String get(String key) {
        return get(key, "");
    }

    public static String get(String key, String defaultValue) {
        String value = System.getProperty(key);
        if (isBlank(value)) {
            value = System.getenv(toEnvName(key));
        }
        if (isBlank(value)) {
            value = ENV_FILE.getProperty(key);
        }
        if (isBlank(value)) {
            value = DEFAULTS.getProperty(key);
        }
        return isBlank(value) ? defaultValue : value.trim();
    }

    public static int getInt(String key, int defaultValue) {
        String value = get(key, null);
        return value == null ? defaultValue : Integer.parseInt(value);
    }

    public static double getDouble(String key, double defaultValue) {
        String value = get(key, null);
        return value == null ? defaultValue : Double.parseDouble(value);
    }

    public static boolean getBoolean(String key, boolean defaultValue) {
        String value = get(key, null);
        return value == null ? defaultValue : Boolean.parseBoolean(value);
    }

    /** Returns the active environment name (-Denv=...), or "default" when unset. */
    public static String environment() {
        return System.getProperty("env", "default");
    }

    static String toEnvName(String key) {
        return key.replace('.', '_').toUpperCase(Locale.ROOT);
    }

    private static Properties loadEnvironmentFile() {
        String env = System.getProperty("env");
        if (isBlank(env)) {
            return new Properties();
        }
        Properties props = load("framework-" + env + ".properties");
        if (props.isEmpty()) {
            throw new IllegalStateException("No framework-" + env + ".properties found on the classpath");
        }
        return props;
    }

    private static Properties load(String resource) {
        Properties props = new Properties();
        try (InputStream in = FrameworkConfig.class.getClassLoader().getResourceAsStream(resource)) {
            if (in != null) {
                props.load(in);
            }
        } catch (IOException e) {
            throw new IllegalStateException("Cannot read " + resource, e);
        }
        return props;
    }

    private static boolean isBlank(String s) {
        return s == null || s.isBlank();
    }
}
