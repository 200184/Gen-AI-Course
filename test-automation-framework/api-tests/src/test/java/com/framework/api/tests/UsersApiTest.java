package com.framework.api.tests;

import com.framework.api.ApiClient;
import com.framework.api.model.User;
import com.framework.core.data.TestData;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

import java.util.List;

import static io.restassured.module.jsv.JsonSchemaValidator.matchesJsonSchemaInClasspath;
import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.containsString;

@Tag("api")
@DisplayName("Users API")
class UsersApiTest {

    private final ApiClient api = ApiClient.create();

    @Test
    @Tag("smoke")
    @DisplayName("GET /api/users returns a list that matches the schema")
    void listUsers() {
        api.get("/api/users")
                .then()
                .statusCode(200)
                .body(matchesJsonSchemaInClasspath("schemas/user-list.schema.json"));
    }

    @Test
    @DisplayName("POST /api/users creates a user that can be read back")
    void createAndFetchUser() {
        String email = TestData.uniqueEmail("create");
        User created = api.post("/api/users", java.util.Map.of("name", TestData.randomName(), "email", email))
                .then()
                .statusCode(201)
                .extract().as(User.class);

        assertThat(created.id()).isPositive();
        assertThat(created.email()).isEqualTo(email);

        User fetched = api.get("/api/users/" + created.id()).then().statusCode(200).extract().as(User.class);
        assertThat(fetched).isEqualTo(created);
    }

    @Test
    @DisplayName("POST /api/users rejects a duplicate email with 409")
    void duplicateEmailIsRejected() {
        String email = TestData.uniqueEmail("dup");
        api.post("/api/users", java.util.Map.of("name", "First", "email", email)).then().statusCode(201);

        api.post("/api/users", java.util.Map.of("name", "Second", "email", email))
                .then()
                .statusCode(409)
                .body("error", containsString("already exists"));
    }

    @Test
    @DisplayName("POST /api/users rejects an invalid payload with 400")
    void invalidPayloadIsRejected() {
        api.post("/api/users", java.util.Map.of("name", "", "email", "not-an-email"))
                .then()
                .statusCode(400);
    }

    @Test
    @DisplayName("GET /api/users/{id} returns 404 for an unknown id")
    void unknownUserReturns404() {
        api.get("/api/users/999999").then().statusCode(404).body("error", containsString("not found"));
    }

    @Test
    @DisplayName("DELETE removes the user, and a second delete returns 404")
    void deleteUser() {
        User user = api.post("/api/users", java.util.Map.of("name", "Temp", "email", TestData.uniqueEmail("del")))
                .then().statusCode(201).extract().as(User.class);

        api.delete("/api/users/" + user.id()).then().statusCode(204);
        api.get("/api/users/" + user.id()).then().statusCode(404);
        api.delete("/api/users/" + user.id()).then().statusCode(404);
    }

    @Test
    @DisplayName("list endpoint returns the seeded users")
    void seededUsersArePresent() {
        List<User> users = List.of(api.get("/api/users").then().statusCode(200).extract().as(User[].class));
        assertThat(users).extracting(User::email).contains("alice@example.com", "bob@example.com");
    }
}
