package com.framework.ui.pages;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;

/** Base page object. Subclasses expose user-level actions and never leak raw selectors to tests. */
public abstract class BasePage {

    protected final Page page;

    protected BasePage(Page page) {
        this.page = page;
    }

    protected Locator byId(String id) {
        return page.locator("#" + id);
    }

    public String currentPath() {
        return java.net.URI.create(page.url()).getPath();
    }

    public String title() {
        return page.title();
    }
}
