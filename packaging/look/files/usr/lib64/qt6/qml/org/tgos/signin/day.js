.pragma library
// The day without its year, and the time without "AM" or "PM", each in the order and with the signs of the language that is set

// `form` is the language's own long form of a day ("dddd, MMMM d, yyyy"); text in quotes belongs to the words beside it
function withoutYear(form) {
    const quoted = "(?:'[^']*'\\s*)?", short = form
        .replace(new RegExp(`[\\s,،、/.]*${quoted}\\by+\\s*(?:'[^']*'|г\\.|р\\.|年|년)?\\.?\\s*$`), "")            // at the end
        .replace(new RegExp(`^\\s*y+\\s*(?:'[^']*'|年|년|թ\\.)?[.,،]?\\s*(?:'[^']*'\\s*)?`), "")                       // at the start
        .replace(new RegExp(`([\\s,،])\\s*y+\\.?\\s*(?:'[^']*'|年|년)?[,،]?\\s*`), (_, sign) => sign.trim() ? sign + " " : sign);                          // in the middle
    const bare = short.replace(/'[^']*'/g, "");
    // a form that this rule does not understand stays as it is: a year is no harm
    return /d/.test(bare.replace(/dddd?/, "")) && /M/.test(bare) && !/y/.test(bare) && !/^[(]/.test(bare) && short.split("'").length % 2 === 1 ? short.trim() : form;
}

function time(text, marks) {
    for (const mark of marks) {
        if (mark) {
            text = text.replace(mark, "");
        }
    }
    return text.trim();
}
