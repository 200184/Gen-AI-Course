package com.framework.ui.tests;

import com.framework.core.config.FrameworkConfig;
import com.framework.ui.BaseUiTest;
import com.framework.ui.pages.DashboardPage;
import com.framework.ui.pages.LoginPage;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

@Tag("ui")
@DisplayName("Login")
class LoginTest extends BaseUiTest {

    @Test
    @Tag("smoke")
    @DisplayName("valid credentials open the dashboard")
    void validLoginShowsDashboard() {
        open("/login");
        DashboardPage dashboard = new LoginPage(page())
                .enterUsername(FrameworkConfig.get("demo.username"))
                .enterPassword(FrameworkConfig.get("demo.password"))
                .submitExpectingSuccess();

        assertThat(dashboard.welcomeHeading()).containsText("Welcome, " + FrameworkConfig.get("demo.username"));
    }

    @Test
    @Tag("regression")
    @DisplayName("invalid credentials show an error and stay on the login page")
    void invalidLoginShowsError() {
        open("/login");
        LoginPage login = new LoginPage(page())
                .enterUsername("nobody")
                .enterPassword("wrong-password")
                .submitExpectingFailure();

        assertThat(login.errorMessage()).isVisible();
        assertThat(login.errorMessage()).containsText("invalid");
        org.junit.jupiter.api.Assertions.assertEquals("/login", login.currentPath());
    }

    @Test
    @Tag("regression")
    @DisplayName("logout returns to the login page")
    void logoutReturnsToLogin() {
        open("/login");
        DashboardPage dashboard = new LoginPage(page())
                .enterUsername(FrameworkConfig.get("demo.username"))
                .enterPassword(FrameworkConfig.get("demo.password"))
                .submitExpectingSuccess();

        LoginPage login = dashboard.logout();
        assertThat(login.errorMessage()).isHidden();
        org.junit.jupiter.api.Assertions.assertEquals("/login", login.currentPath());
    }
}
