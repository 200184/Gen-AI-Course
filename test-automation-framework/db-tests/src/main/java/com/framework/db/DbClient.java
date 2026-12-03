package com.framework.db;

import com.framework.core.config.FrameworkConfig;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.Optional;

/**
 * Minimal JDBC helper for tests. Connection settings come from db.* config, so the same
 * tests run against in-memory H2 (default) or a real PostgreSQL/MySQL instance.
 */
public final class DbClient implements AutoCloseable {

    @FunctionalInterface
    public interface RowMapper<T> {
        T map(ResultSet rs) throws SQLException;
    }

    /** Constraint kinds the tests assert on. SQLState codes differ between databases. */
    public enum Constraint { UNIQUE, CHECK, FOREIGN_KEY }

    /** Accepted SQLState codes per database product. H2 uses 23503 for deletes and 23506 for inserts. */
    private static final Map<String, Map<Constraint, Set<String>>> SQL_STATES = Map.of(
            "H2", Map.of(
                    Constraint.UNIQUE, Set.of("23505"),
                    Constraint.CHECK, Set.of("23513"),
                    Constraint.FOREIGN_KEY, Set.of("23503", "23506")),
            "PostgreSQL", Map.of(
                    Constraint.UNIQUE, Set.of("23505"),
                    Constraint.CHECK, Set.of("23514"),
                    Constraint.FOREIGN_KEY, Set.of("23503")));

    private final Connection connection;
    private final String product;

    private DbClient(Connection connection) {
        this.connection = connection;
        this.product = productName(connection);
    }

    private static String productName(Connection connection) {
        try {
            return connection.getMetaData().getDatabaseProductName();
        } catch (SQLException e) {
            throw new IllegalStateException("Cannot read database metadata", e);
        }
    }

    /**
     * True when the SQLException is the given constraint violation for the connected database.
     * Falls back to the SQL-standard class 23 (integrity constraint violation) for unknown products.
     */
    public boolean isViolation(SQLException e, Constraint constraint) {
        Map<Constraint, Set<String>> codes = SQL_STATES.get(product);
        if (codes == null) {
            return e.getSQLState() != null && e.getSQLState().startsWith("23");
        }
        return codes.get(constraint).contains(e.getSQLState());
    }

    public static DbClient connect() {
        try {
            return new DbClient(DriverManager.getConnection(
                    FrameworkConfig.get("db.url"),
                    FrameworkConfig.get("db.user", ""),
                    FrameworkConfig.get("db.password", "")));
        } catch (SQLException e) {
            throw new IllegalStateException("Cannot connect to " + FrameworkConfig.get("db.url"), e);
        }
    }

    /** Runs a classpath SQL script. Statements are separated by ';' at the end of a line. */
    public void runScript(String classpathResource) {
        for (String statement : readStatements(classpathResource)) {
            update(statement);
        }
    }

    public <T> List<T> query(String sql, RowMapper<T> mapper, Object... params) {
        try (PreparedStatement ps = prepare(sql, params); ResultSet rs = ps.executeQuery()) {
            List<T> rows = new ArrayList<>();
            while (rs.next()) {
                rows.add(mapper.map(rs));
            }
            return rows;
        } catch (SQLException e) {
            throw new IllegalStateException("Query failed: " + sql, e);
        }
    }

    public Optional<String> queryString(String sql, Object... params) {
        return query(sql, rs -> rs.getString(1), params).stream().findFirst();
    }

    public long queryLong(String sql, Object... params) {
        return query(sql, rs -> rs.getLong(1), params).stream().findFirst().orElseThrow();
    }

    /** Executes INSERT/UPDATE/DELETE/DDL and returns the affected row count. */
    public int update(String sql, Object... params) {
        try (PreparedStatement ps = prepare(sql, params)) {
            return ps.executeUpdate();
        } catch (SQLException e) {
            throw new DbException(sql, e);
        }
    }

    /** Like update(), but returns the exception so tests can assert on SQLState (for example 23505 = unique). */
    public SQLException expectFailure(String sql, Object... params) {
        try (PreparedStatement ps = prepare(sql, params)) {
            ps.executeUpdate();
        } catch (SQLException e) {
            return e;
        }
        throw new AssertionError("Expected the statement to fail but it succeeded: " + sql);
    }

    public void beginTransaction() {
        setAutoCommit(false);
    }

    public void commit() {
        try {
            connection.commit();
            connection.setAutoCommit(true);
        } catch (SQLException e) {
            throw new IllegalStateException("Commit failed", e);
        }
    }

    public void rollback() {
        try {
            connection.rollback();
            connection.setAutoCommit(true);
        } catch (SQLException e) {
            throw new IllegalStateException("Rollback failed", e);
        }
    }

    private void setAutoCommit(boolean value) {
        try {
            connection.setAutoCommit(value);
        } catch (SQLException e) {
            throw new IllegalStateException("Cannot change auto-commit", e);
        }
    }

    private PreparedStatement prepare(String sql, Object... params) throws SQLException {
        PreparedStatement ps = connection.prepareStatement(sql);
        for (int i = 0; i < params.length; i++) {
            ps.setObject(i + 1, params[i]);
        }
        return ps;
    }

    private static List<String> readStatements(String resource) {
        StringBuilder all = new StringBuilder();
        try (InputStream in = Thread.currentThread().getContextClassLoader().getResourceAsStream(resource)) {
            if (in == null) {
                throw new IllegalArgumentException("SQL resource not found: " + resource);
            }
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                reader.lines().filter(line -> !line.trim().startsWith("--")).forEach(line -> all.append(line).append('\n'));
            }
        } catch (IOException e) {
            throw new IllegalStateException("Cannot read " + resource, e);
        }
        List<String> statements = new ArrayList<>();
        for (String part : all.toString().split(";\\s*\n")) {
            if (!part.isBlank()) {
                statements.add(part.trim());
            }
        }
        return statements;
    }

    @Override
    public void close() {
        try {
            connection.close();
        } catch (SQLException e) {
            throw new IllegalStateException("Cannot close connection", e);
        }
    }

    /** Wraps SQL failures with the statement text so reports show what went wrong. */
    public static final class DbException extends RuntimeException {
        private final SQLException cause;

        DbException(String sql, SQLException cause) {
            super("Statement failed [" + cause.getSQLState() + "]: " + sql + " -> " + cause.getMessage(), cause);
            this.cause = cause;
        }

        public String sqlState() {
            return cause.getSQLState();
        }
    }
}
