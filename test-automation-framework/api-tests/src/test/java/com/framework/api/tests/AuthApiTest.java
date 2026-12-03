package com.framework.api.tests;

import com.framework.api.ApiClient;
import com.framework.core.config.FrameworkConfig;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.notNullValue;

@Tag("api")
@DisplayName("Auth API")
class AuthApiTest {

    private final ApiClient api = ApiClient.create();

    @Test
    @Tag("smoke")
    @DisplayName("health endpoint reports UP")
    void healthIsUp() {
        api.get("/api/health").then().statusCode(200).body("status", org.hamcrest.Matchers.equalTo("UP"));
    }

    @Test
    @DisplayName("valid credentials return a token")
    void loginReturnsToken() {
        String token = api.post("/api/login", Map.of(
                        "username", FrameworkConfig.get("demo.username"),
                        "password", FrameworkConfig.get("demo.password")))
                .then()
                .statusCode(200)
                .body("token", notNullValue())
                .extract().path("token");

        assertThat(token).hasSize(36);
    }

    @Test
    @DisplayName("invalid credentials return 401")
    void loginWithBadPasswordIsRejected() {
        api.post("/api/login", Map.of("username", FrameworkConfig.get("demo.username"), "password", "bad"))
                .then()
                .statusCode(401)
                .body("error", org.hamcrest.Matchers.equalTo("Invalid credentials"));
    }
}
