package com.framework.db.tests;

import com.framework.db.BaseDbTest;
import com.framework.db.DbClient;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.sql.SQLException;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.catchThrowableOfType;

@Tag("db")
@DisplayName("Users table")
class UserTableTest extends BaseDbTest {

    @Test
    @Tag("smoke")
    @DisplayName("seed data is loaded")
    void seedDataIsPresent() {
        assertThat(db.queryLong("SELECT COUNT(*) FROM users")).isEqualTo(2);
    }

    @Test
    @DisplayName("inserted user can be read back with the same values")
    void insertedUserRoundTrips() {
        db.update("INSERT INTO users (name, email) VALUES (?, ?)", "Carol Test", "carol@example.com");

        var row = db.query("SELECT name, email, status FROM users WHERE email = ?",
                rs -> new String[]{rs.getString("name"), rs.getString("email"), rs.getString("status")},
                "carol@example.com");

        assertThat(row).hasSize(1);
        assertThat(row.get(0)).containsExactly("Carol Test", "carol@example.com", "ACTIVE");
    }

    @Test
    @DisplayName("duplicate email violates the unique constraint")
    void duplicateEmailIsRejected() {
        SQLException e = db.expectFailure(
                "INSERT INTO users (name, email) VALUES (?, ?)", "Clone", "alice@example.com");
        assertThat(db.isViolation(e, DbClient.Constraint.UNIQUE)).as(e.getMessage()).isTrue();
    }

    @ParameterizedTest(name = "status ''{0}'' is rejected")
    @ValueSource(strings = {"DELETED", "pending", ""})
    @DisplayName("status must be ACTIVE or INACTIVE")
    void invalidStatusIsRejected(String status) {
        SQLException e = db.expectFailure(
                "INSERT INTO users (name, email, status) VALUES (?, ?, ?)",
                "Bad Status", "bad-" + status.hashCode() + "@example.com", status);
        assertThat(db.isViolation(e, DbClient.Constraint.CHECK)).as(e.getMessage()).isTrue();
    }

    @Test
    @DisplayName("an order cannot reference a user that does not exist")
    void orderNeedsExistingUser() {
        SQLException e = db.expectFailure(
                "INSERT INTO orders (user_id, amount, status) VALUES (?, ?, ?)", 9999L, 10.0, "PAID");
        assertThat(db.isViolation(e, DbClient.Constraint.FOREIGN_KEY)).as(e.getMessage()).isTrue();
    }

    @Test
    @DisplayName("negative order amounts are rejected")
    void negativeAmountIsRejected() {
        SQLException e = db.expectFailure(
                "INSERT INTO orders (user_id, amount, status) VALUES (?, ?, ?)", 1L, -5.0, "PAID");
        assertThat(db.isViolation(e, DbClient.Constraint.CHECK)).as(e.getMessage()).isTrue();
    }

    @Test
    @DisplayName("rolled-back changes are not visible afterwards")
    void rollbackDiscardsChanges() {
        db.beginTransaction();
        db.update("INSERT INTO users (name, email) VALUES (?, ?)", "Temp", "temp@example.com");
        assertThat(db.queryLong("SELECT COUNT(*) FROM users")).isEqualTo(3);

        db.rollback();

        assertThat(db.queryLong("SELECT COUNT(*) FROM users")).isEqualTo(2);
    }

    @Test
    @DisplayName("order totals per user match the seed data")
    void orderTotalsPerUser() {
        var totals = db.query(
                "SELECT u.email, SUM(o.amount) FROM users u JOIN orders o ON o.user_id = u.id "
                        + "GROUP BY u.email ORDER BY u.email",
                rs -> rs.getString(1) + "=" + rs.getBigDecimal(2).stripTrailingZeros().toPlainString());

        assertThat(totals).containsExactly("alice@example.com=150.5", "bob@example.com=75.25");
    }

    @Test
    @DisplayName("deleting a user with orders is blocked by the foreign key")
    void cannotDeleteUserWithOrders() {
        DbClient.DbException ex = catchThrowableOfType(
                () -> db.update("DELETE FROM users WHERE id = ?", 1L), DbClient.DbException.class);

        assertThat(ex).isNotNull();
        assertThat(db.isViolation((SQLException) ex.getCause(), DbClient.Constraint.FOREIGN_KEY)).isTrue();
    }
}
