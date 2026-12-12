package cn.qingheng.app

import org.json.JSONObject

data class CloudRecord(val entry: Entry, val cloudId: String, val generation: Long, val remotePhoto: String)

object CloudJson {
    fun encode(e: Entry, photo: String) = JSONObject().apply {
        put("date", e.date); put("name", e.name); put("meal", e.meal); put("kcal", e.kcal)
        put("protein", e.protein ?: JSONObject.NULL); put("fat", e.fat ?: JSONObject.NULL)
        put("carbs", e.carbs ?: JSONObject.NULL); put("sodium", e.sodium ?: JSONObject.NULL)
        put("details", e.details); put("portion", e.portion); put("photo", photo)
    }
    fun decode(j: JSONObject, photo: String): Entry {
        fun number(key: String) = if (j.isNull(key)) null else j.getDouble(key)
        return Entry(date = j.getString("date"), kind = "food", name = j.getString("name"), kcal = j.getDouble("kcal"),
            protein = number("protein"), fat = number("fat"), carbs = number("carbs"), sodium = number("sodium"),
            meal = Meal.from(j.optString("meal")).key, details = j.optString("details", ""), portion = j.optString("portion", ""), photo = photo)
    }
}
