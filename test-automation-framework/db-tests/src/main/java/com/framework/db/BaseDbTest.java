package com.framework.db;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;

/**
 * Resets the demo schema before every test so tests are independent and can run in any order.
 * Subclasses use the protected {@link #db} client.
 */
public abstract class BaseDbTest {

    protected DbClient db;

    @BeforeEach
    void resetSchema() {
        db = DbClient.connect();
        db.runScript("db/schema.sql");
    }

    @AfterEach
    void disconnect() {
        if (db != null) {
            db.close();
            db = null;
        }
    }
}
