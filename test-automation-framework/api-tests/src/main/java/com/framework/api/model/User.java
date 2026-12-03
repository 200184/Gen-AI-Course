package com.framework.api.model;

/** Response model for /api/users. Records are immutable and map directly from JSON. */
public record User(long id, String name, String email) {
}
