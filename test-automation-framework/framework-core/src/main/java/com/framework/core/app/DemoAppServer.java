package com.framework.core.app;

import com.framework.core.config.FrameworkConfig;
import com.framework.core.json.JsonUtils;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicLong;

/**
 * A tiny in-process web app used as the default system under test, so the
 * whole framework runs offline. It offers:
 *   - an HTML login/dashboard flow (UI tests)
 *   - a JSON REST API under /api (API and performance tests)
 * Replace it by setting app.baseUrl to a real environment.
 */
public final class DemoAppServer {

    static final String SESSION_COOKIE = "session";

    private final Map<Long, Map<String, Object>> users = new ConcurrentHashMap<>();
    private final AtomicLong ids = new AtomicLong(0);
    private final Map<String, String> sessions = new ConcurrentHashMap<>();
    private final String demoUser = FrameworkConfig.get("demo.username", "tester");
    private final String demoPassword = FrameworkConfig.get("demo.password", "secret");
    private HttpServer server;

    DemoAppServer() {
        createUser("Alice Example", "alice@example.com");
        createUser("Bob Example", "bob@example.com");
    }

    synchronized String start() {
        if (server != null) {
            return baseUrl();
        }
        try {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/", this::route);
            server.setExecutor(Executors.newFixedThreadPool(16, r -> {
                Thread t = new Thread(r, "demo-app");
                t.setDaemon(true);
                return t;
            }));
            server.start();
            return baseUrl();
        } catch (IOException e) {
            throw new IllegalStateException("Could not start demo app", e);
        }
    }

    private String baseUrl() {
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    private void route(HttpExchange ex) throws IOException {
        try {
            String path = ex.getRequestURI().getPath();
            String method = ex.getRequestMethod();

            if (path.equals("/") && method.equals("GET")) {
                redirect(ex, "/login", null);
            } else if (path.equals("/login") && method.equals("GET")) {
                html(ex, 200, loginPage(null));
            } else if (path.equals("/login") && method.equals("POST")) {
                handleLogin(ex);
            } else if (path.equals("/dashboard") && method.equals("GET")) {
                handleDashboard(ex);
            } else if (path.equals("/logout")) {
                String token = sessionToken(ex);
                if (token != null) {
                    sessions.remove(token);
                }
                redirect(ex, "/login", "session=; Path=/; Max-Age=0");
            } else if (path.equals("/api/health") && method.equals("GET")) {
                json(ex, 200, Map.of("status", "UP"));
            } else if (path.equals("/api/login") && method.equals("POST")) {
                handleApiLogin(ex);
            } else if (path.equals("/api/users")) {
                handleUsers(ex, method);
            } else if (path.startsWith("/api/users/")) {
                handleUser(ex, method, path.substring("/api/users/".length()));
            } else {
                json(ex, 404, Map.of("error", "Not found: " + path));
            }
        } catch (RuntimeException e) {
            json(ex, 500, Map.of("error", String.valueOf(e.getMessage())));
        } finally {
            ex.close();
        }
    }

    // ---- HTML flow -------------------------------------------------------

    private void handleLogin(HttpExchange ex) throws IOException {
        Map<String, String> form = parseForm(readBody(ex));
        String username = form.getOrDefault("username", "");
        String password = form.getOrDefault("password", "");
        if (demoUser.equals(username) && demoPassword.equals(password)) {
            String token = UUID.randomUUID().toString();
            sessions.put(token, username);
            redirect(ex, "/dashboard", SESSION_COOKIE + "=" + token + "; Path=/; HttpOnly");
        } else {
            html(ex, 200, loginPage("Your username is invalid!"));
        }
    }

    private void handleDashboard(HttpExchange ex) throws IOException {
        String token = sessionToken(ex);
        if (token == null || !sessions.containsKey(token)) {
            redirect(ex, "/login", null);
            return;
        }
        String name = sessions.get(token);
        html(ex, 200, """
                <!doctype html><html><head><title>Dashboard</title></head>
                <body><h1 id="welcome">Welcome, %s</h1>
                <a id="logout" href="/logout">Logout</a></body></html>
                """.formatted(escape(name)));
    }

    private String loginPage(String error) {
        String flash = error == null ? "" : "<div id=\"flash\" class=\"error\">" + escape(error) + "</div>";
        return """
                <!doctype html><html><head><title>Login</title></head>
                <body><h2>Login Page</h2>%s
                <form id="login-form" method="post" action="/login">
                  <label for="username">Username</label>
                  <input id="username" name="username" type="text">
                  <label for="password">Password</label>
                  <input id="password" name="password" type="password">
                  <button id="login-button" type="submit">Login</button>
                </form></body></html>
                """.formatted(flash);
    }

    // ---- JSON API --------------------------------------------------------

    private void handleApiLogin(HttpExchange ex) throws IOException {
        Map<String, Object> body = JsonUtils.fromJson(readBody(ex));
        String username = String.valueOf(body.getOrDefault("username", ""));
        String password = String.valueOf(body.getOrDefault("password", ""));
        if (demoUser.equals(username) && demoPassword.equals(password)) {
            String token = UUID.randomUUID().toString();
            sessions.put(token, username);
            json(ex, 200, Map.of("token", token));
        } else {
            json(ex, 401, Map.of("error", "Invalid credentials"));
        }
    }

    private void handleUsers(HttpExchange ex, String method) throws IOException {
        if (method.equals("GET")) {
            json(ex, 200, List.copyOf(users.values()));
        } else if (method.equals("POST")) {
            Map<String, Object> body = JsonUtils.fromJson(readBody(ex));
            String name = String.valueOf(body.getOrDefault("name", "")).trim();
            String email = String.valueOf(body.getOrDefault("email", "")).trim();
            if (name.isEmpty() || !email.contains("@")) {
                json(ex, 400, Map.of("error", "name and a valid email are required"));
                return;
            }
            if (users.values().stream().anyMatch(u -> email.equals(u.get("email")))) {
                json(ex, 409, Map.of("error", "email already exists"));
                return;
            }
            json(ex, 201, createUser(name, email));
        } else {
            json(ex, 405, Map.of("error", "Method not allowed"));
        }
    }

    private void handleUser(HttpExchange ex, String method, String idText) throws IOException {
        long id;
        try {
            id = Long.parseLong(idText);
        } catch (NumberFormatException e) {
            json(ex, 400, Map.of("error", "id must be numeric"));
            return;
        }
        Optional<Map<String, Object>> user = Optional.ofNullable(users.get(id));
        switch (method) {
            case "GET" -> {
                if (user.isPresent()) {
                    json(ex, 200, user.get());
                } else {
                    json(ex, 404, Map.of("error", "User " + id + " not found"));
                }
            }
            case "DELETE" -> {
                if (users.remove(id) != null) {
                    ex.sendResponseHeaders(204, -1);
                } else {
                    json(ex, 404, Map.of("error", "User " + id + " not found"));
                }
            }
            default -> json(ex, 405, Map.of("error", "Method not allowed"));
        }
    }

    private Map<String, Object> createUser(String name, String email) {
        long id = ids.incrementAndGet();
        Map<String, Object> user = Map.of("id", id, "name", name, "email", email);
        users.put(id, user);
        return user;
    }

    // ---- helpers ---------------------------------------------------------

    private static void json(HttpExchange ex, int status, Object body) throws IOException {
        send(ex, status, "application/json", JsonUtils.toJson(body), null);
    }

    private static void html(HttpExchange ex, int status, String body) throws IOException {
        send(ex, status, "text/html; charset=utf-8", body, null);
    }

    private static void redirect(HttpExchange ex, String location, String setCookie) throws IOException {
        ex.getResponseHeaders().set("Location", location);
        send(ex, 302, "text/plain", "", setCookie);
    }

    private static void send(HttpExchange ex, int status, String type, String body, String setCookie)
            throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().set("Content-Type", type);
        if (setCookie != null) {
            ex.getResponseHeaders().add("Set-Cookie", setCookie);
        }
        ex.sendResponseHeaders(status, bytes.length == 0 ? -1 : bytes.length);
        if (bytes.length > 0) {
            try (OutputStream out = ex.getResponseBody()) {
                out.write(bytes);
            }
        }
    }

    private static String readBody(HttpExchange ex) throws IOException {
        return new String(ex.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
    }

    private static Map<String, String> parseForm(String body) {
        Map<String, String> form = new java.util.HashMap<>();
        for (String pair : body.split("&")) {
            String[] kv = pair.split("=", 2);
            if (kv.length == 2) {
                form.put(decode(kv[0]), decode(kv[1]));
            }
        }
        return form;
    }

    private static String decode(String s) {
        return URLDecoder.decode(s, StandardCharsets.UTF_8);
    }

    private static String sessionToken(HttpExchange ex) {
        String cookies = ex.getRequestHeaders().getFirst("Cookie");
        if (cookies == null) {
            return null;
        }
        for (String part : cookies.split(";")) {
            String[] kv = part.trim().split("=", 2);
            if (kv.length == 2 && kv[0].equals(SESSION_COOKIE)) {
                return kv[1];
            }
        }
        return null;
    }

    private static String escape(String s) {
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;");
    }
}
