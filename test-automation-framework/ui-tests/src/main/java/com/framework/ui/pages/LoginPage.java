package com.framework.ui.pages;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;

public class LoginPage extends BasePage {

    public LoginPage(Page page) {
        super(page);
    }

    public LoginPage enterUsername(String username) {
        byId("username").fill(username);
        return this;
    }

    public LoginPage enterPassword(String password) {
        byId("password").fill(password);
        return this;
    }

    /** Submits the form. Returns the dashboard page object when the login succeeded. */
    public DashboardPage submitExpectingSuccess() {
        byId("login-button").click();
        page.waitForURL("**/dashboard");
        return new DashboardPage(page);
    }

    public LoginPage submitExpectingFailure() {
        byId("login-button").click();
        return this;
    }

    public Locator errorMessage() {
        return byId("flash");
    }
}
