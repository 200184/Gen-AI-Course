package com.framework.ui.pages;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;

public class DashboardPage extends BasePage {

    public DashboardPage(Page page) {
        super(page);
    }

    public Locator welcomeHeading() {
        return byId("welcome");
    }

    public LoginPage logout() {
        page.locator("#logout").click();
        page.waitForURL("**/login");
        return new LoginPage(page);
    }
}
