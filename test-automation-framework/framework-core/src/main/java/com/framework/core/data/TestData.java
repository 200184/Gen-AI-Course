package com.framework.core.data;

import java.util.UUID;
import java.util.concurrent.ThreadLocalRandom;

/** Generates unique, collision-free test data so tests can run in parallel and repeatedly. */
public final class TestData {

    private TestData() {
    }

    /** e.g. unique("user") -> "user-3f9a2c1b" */
    public static String unique(String prefix) {
        return prefix + "-" + UUID.randomUUID().toString().substring(0, 8);
    }

    public static String uniqueEmail(String prefix) {
        return unique(prefix).toLowerCase() + "@test.example.com";
    }

    public static String randomName() {
        String[] first = {"Alice", "Bob", "Chen", "Divya", "Eve", "Farid", "Grace", "Hiro"};
        String[] last = {"Stone", "Patel", "Okafor", "Lind", "Moreau", "Sato"};
        return first[ThreadLocalRandom.current().nextInt(first.length)] + " "
                + last[ThreadLocalRandom.current().nextInt(last.length)];
    }
}
