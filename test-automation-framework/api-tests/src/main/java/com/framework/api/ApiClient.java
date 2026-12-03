package com.framework.api;

import com.framework.core.app.AppUnderTest;
import com.framework.core.config.FrameworkConfig;
import io.restassured.RestAssured;
import io.restassured.builder.RequestSpecBuilder;
import io.restassured.http.ContentType;
import io.restassured.response.Response;
import io.restassured.specification.RequestSpecification;

/**
 * Thin wrapper over REST Assured that applies the framework's base URL, auth token
 * and JSON defaults. Tests call get/post/delete and assert on the returned Response.
 */
public final class ApiClient {

    private final RequestSpecification spec;

    private ApiClient(RequestSpecification spec) {
        this.spec = spec;
    }

    /** Anonymous client, or with a bearer token when api.token is configured. */
    public static ApiClient create() {
        RequestSpecBuilder builder = new RequestSpecBuilder()
                .setBaseUri(AppUnderTest.baseUrl())
                .setContentType(ContentType.JSON)
                .setAccept(ContentType.JSON);
        String token = FrameworkConfig.get("api.token", "");
        if (!token.isEmpty()) {
            builder.addHeader("Authorization", "Bearer " + token);
        }
        return new ApiClient(builder.build());
    }

    public Response get(String path) {
        return RestAssured.given(spec).log().ifValidationFails().when().get(path);
    }

    public Response post(String path, Object body) {
        return RestAssured.given(spec).body(body).log().ifValidationFails().when().post(path);
    }

    public Response delete(String path) {
        return RestAssured.given(spec).log().ifValidationFails().when().delete(path);
    }
}
