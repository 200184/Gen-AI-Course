package com.framework.core.retry;

import java.time.Duration;
import java.util.function.Supplier;

/** Polls a condition until it becomes true, for eventually-consistent UI, API and DB state. */
public final class Retry {

    private Retry() {
    }

    public static void until(String description, Duration timeout, Duration interval, Supplier<Boolean> condition) {
        long deadline = System.nanoTime() + timeout.toNanos();
        while (true) {
            if (Boolean.TRUE.equals(condition.get())) {
                return;
            }
            if (System.nanoTime() >= deadline) {
                throw new AssertionError("Timed out after " + timeout.toMillis() + " ms waiting for: " + description);
            }
            sleep(interval);
        }
    }

    public static <T> T fetch(String description, Duration timeout, Duration interval, Supplier<T> supplier,
                              java.util.function.Predicate<T> accept) {
        long deadline = System.nanoTime() + timeout.toNanos();
        T last = null;
        while (true) {
            last = supplier.get();
            if (accept.test(last)) {
                return last;
            }
            if (System.nanoTime() >= deadline) {
                throw new AssertionError("Timed out waiting for: " + description + ". Last value: " + last);
            }
            sleep(interval);
        }
    }

    private static void sleep(Duration d) {
        try {
            Thread.sleep(d.toMillis());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted while waiting", e);
        }
    }
}
