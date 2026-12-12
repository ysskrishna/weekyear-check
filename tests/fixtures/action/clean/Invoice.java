import java.time.format.DateTimeFormatter;

class Invoice {
    static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("yyyy-MM-dd");
    static final DateTimeFormatter WEEK = DateTimeFormatter.ofPattern("YYYY-'W'ww-e");
}
